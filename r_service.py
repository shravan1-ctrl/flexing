"""HTTP service for AI-assisted 7 Rs classification with human review.

Endpoints
---------
POST /v1/runs                 classify a JSON batch (one row per application)
POST /v1/runs/csv             classify a raw CSV body (common headers accepted)
GET  /v1/runs                 recent runs
GET  /v1/runs/{run}           run summary
GET  /v1/runs/{run}/apps      rows, optionally ?status=pending_review
POST /v1/runs/{run}/apps/{id}/review   approve or override a decision
GET  /v1/runs/{run}/export    reviewed CSV
GET  /review                  web review queue
GET  /review/{run}            review one run
POST /review/{run}/{id}       review form handler

Run with:  python -m uvicorn r_service:app --host 127.0.0.1 --port 8000
or:        python r_client.py serve
"""

from __future__ import annotations

import csv
import html
import io
import json
import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

import pandas as pd

try:  # optional: honour a local .env when the service is run directly
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # pragma: no cover - python-dotenv is optional at runtime
    pass

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from pydantic import BaseModel

from classifier import DISCOVERY_COLUMNS, R_META, SEVEN_RS, _clean, _normalise_r, classify_application
from dependency_map import (
    build_dependency_report,
    load_dependencies_frame,
    render_graph_html,
)
from discovery_schema import frame_to_records, map_frame
from r_agents import AgentConfig, classify_with_verifier

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = Path(os.getenv("R_SERVICE_DB", str(BASE_DIR / "r_service.db")))
API_KEY = os.getenv("R_API_KEY", "")
LLM_KEY = os.getenv("R_LLM_API_KEY") or os.getenv("OPENAI_API_KEY") or ""
LLM_BASE = os.getenv("R_LLM_BASE_URL") or ""
LLM_MODEL = os.getenv("R_LLM_MODEL") or "gpt-4o-mini"
DEFAULT_THRESHOLD = float(os.getenv("R_CONFIDENCE_THRESHOLD", "0.8"))

_EMPTY_COMPLIANCE = {"", "none", "internal only", "unknown", "n/a", "na"}

app = FastAPI(title="7 Rs Review Service", version="1.0.0")


# --------------------------------------------------------------------------- #
# Storage
# --------------------------------------------------------------------------- #

_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    engine TEXT NOT NULL,
    model TEXT NOT NULL,
    threshold REAL NOT NULL,
    review_all INTEGER NOT NULL,
    source TEXT NOT NULL,
    total INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS apps (
    run_id TEXT NOT NULL,
    app_id TEXT NOT NULL,
    app_name TEXT NOT NULL,
    payload TEXT NOT NULL,
    ai_r TEXT NOT NULL,
    ai_confidence REAL NOT NULL,
    ai_reasoning TEXT NOT NULL,
    ai_risks TEXT NOT NULL,
    verifier_agrees INTEGER,
    verifier_r TEXT,
    verifier_confidence REAL,
    verifier_concerns TEXT,
    final_r TEXT,
    status TEXT NOT NULL,
    review_reasons TEXT NOT NULL,
    error TEXT NOT NULL,
    guardrail INTEGER NOT NULL,
    reviewer TEXT,
    comment TEXT,
    reviewed_at TEXT,
    PRIMARY KEY (run_id, app_id)
);
CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    app_id TEXT NOT NULL,
    action TEXT NOT NULL,
    actor TEXT NOT NULL,
    comment TEXT NOT NULL,
    at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS dependency_edges (
    run_id TEXT NOT NULL,
    source_app_id TEXT NOT NULL,
    target_app_id TEXT NOT NULL,
    dependency_type TEXT NOT NULL,
    criticality TEXT NOT NULL,
    protocol TEXT NOT NULL,
    notes TEXT NOT NULL,
    PRIMARY KEY (run_id, source_app_id, target_app_id, dependency_type)
);
CREATE TABLE IF NOT EXISTS dependency_uploads (
    run_id TEXT PRIMARY KEY,
    uploaded_at TEXT NOT NULL,
    source TEXT NOT NULL,
    stats TEXT NOT NULL
);
"""


@contextmanager
def db() -> Iterator[sqlite3.Connection]:
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    try:
        yield connection
        connection.commit()
    finally:
        connection.close()


def _init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with db() as connection:
        connection.executescript(_SCHEMA)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


_init_db()


def require_key(x_api_key: str | None = Header(default=None)) -> None:
    if API_KEY and x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key header.")


# --------------------------------------------------------------------------- #
# Models and helpers
# --------------------------------------------------------------------------- #


class RunRequest(BaseModel):
    apps: list[dict[str, Any]]
    engine: str = "demo"
    model: str | None = None
    base_url: str | None = None
    threshold: float = DEFAULT_THRESHOLD
    review_all: bool = False
    verify: bool = True
    source: str = "api"


class ReviewRequest(BaseModel):
    decision: str
    reviewer: str
    comment: str = ""


def _compliance_flag(row: dict[str, Any]) -> bool:
    return _clean(row.get("compliance_notes")).lower() not in _EMPTY_COMPLIANCE


def _canonical_rows(apps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    frame = pd.DataFrame(apps)
    mapped, _ = map_frame(frame)
    return frame_to_records(mapped)


def _classify_rows(
    rows: list[dict[str, Any]],
    engine: str,
    model: str,
    base_url: str | None,
    verify: bool,
) -> list[dict[str, Any]]:
    config = AgentConfig(
        api_key=LLM_KEY,
        model=model,
        base_url=base_url,
        verify=verify,
    )
    outputs: list[dict[str, Any]] = []
    for row in rows:
        if engine == "live":
            outputs.append(classify_with_verifier(row, config))
        else:
            outputs.append(
                {
                    "classification": classify_application(row, mode="demo"),
                    "verifier": None,
                    "error": "",
                }
            )
    return outputs


def _gate(
    row: dict[str, Any],
    output: dict[str, Any],
    threshold: float,
    review_all: bool,
) -> tuple[str, str | None, list[str]]:
    result = output["classification"]
    verifier = output["verifier"]
    reasons: list[str] = []

    if review_all:
        reasons.append("review-all mode")
    if _compliance_flag(row):
        reasons.append("compliance scope")
    confidence = float(result.get("confidence_score") or 0.0)
    if confidence < threshold:
        reasons.append(
            f"confidence {confidence * 100:.0f}% is below the {threshold * 100:.0f}% auto-approval bar"
        )
    if verifier:
        if not verifier.get("agrees", True):
            reasons.append(f"verifier agent suggests {verifier.get('suggested_r')}")
        if float(verifier.get("confidence") or 0.0) < 0.6:
            reasons.append("verifier agent confidence below 60%")
    if output.get("error"):
        reasons.append("AI or verifier call failed")

    if reasons:
        return "pending_review", None, reasons
    return "auto_approved", str(result.get("primary_r")), reasons


def _serialise(row: sqlite3.Row) -> dict[str, Any]:
    item = dict(row)
    for field, target in (
        ("payload", "payload"),
        ("ai_risks", "ai_risks"),
        ("verifier_concerns", "verifier_concerns"),
        ("review_reasons", "review_reasons"),
    ):
        raw = item.get(field)
        if isinstance(raw, str) and raw:
            try:
                item[target] = json.loads(raw)
            except json.JSONDecodeError:
                item[target] = []
    item["ai_confidence_pct"] = int(round(float(item["ai_confidence"]) * 100))
    if item.get("verifier_confidence") is not None:
        item["verifier_confidence_pct"] = int(round(float(item["verifier_confidence"]) * 100))
    item["ai_confidence"] = float(item["ai_confidence"])
    item["guardrail"] = bool(item["guardrail"])
    item["verifier_agrees"] = (
        None if item.get("verifier_agrees") is None else bool(item["verifier_agrees"])
    )
    return item


def _run_summary(connection: sqlite3.Connection, run_id: str) -> dict[str, Any]:
    run = connection.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
    if run is None:
        raise HTTPException(status_code=404, detail=f"Unknown run: {run_id}")

    counts = {
        row["status"]: row["total"]
        for row in connection.execute(
            "SELECT status, COUNT(*) AS total FROM apps WHERE run_id = ? GROUP BY status",
            (run_id,),
        )
    }
    total = int(run["total"])
    decided = sum(counts.get(status, 0) for status in ("auto_approved", "approved", "overridden"))
    return {
        "run_id": run_id,
        "created_at": run["created_at"],
        "engine": run["engine"],
        "model": run["model"],
        "threshold": run["threshold"],
        "review_all": bool(run["review_all"]),
        "source": run["source"],
        "total": total,
        "counts": {
            "auto_approved": counts.get("auto_approved", 0),
            "pending_review": counts.get("pending_review", 0),
            "approved": counts.get("approved", 0),
            "overridden": counts.get("overridden", 0),
        },
        "decided": decided,
        "pending": counts.get("pending_review", 0),
        "review_url": f"/review/{run_id}",
    }


def _apply_review(
    connection: sqlite3.Connection,
    run_id: str,
    app_id: str,
    decision: str,
    reviewer: str,
    comment: str,
) -> dict[str, Any]:
    normalised = _normalise_r(decision)
    if normalised is None:
        raise HTTPException(
            status_code=422,
            detail=f"decision must be one of: {', '.join(SEVEN_RS)}",
        )
    reviewer = reviewer.strip()
    if not reviewer:
        raise HTTPException(status_code=422, detail="reviewer is required")
    if not comment.strip():
        comment = ""

    current = connection.execute(
        "SELECT * FROM apps WHERE run_id = ? AND app_id = ?", (run_id, app_id)
    ).fetchone()
    if current is None:
        raise HTTPException(status_code=404, detail=f"Unknown application {app_id} in {run_id}")

    status = "approved" if normalised == current["ai_r"] else "overridden"
    reviewed_at = _now()
    connection.execute(
        """
        UPDATE apps
           SET final_r = ?, status = ?, reviewer = ?, comment = ?, reviewed_at = ?
         WHERE run_id = ? AND app_id = ?
        """,
        (normalised, status, reviewer, comment, reviewed_at, run_id, app_id),
    )
    connection.execute(
        "INSERT INTO audit (run_id, app_id, action, actor, comment, at) VALUES (?, ?, ?, ?, ?, ?)",
        (run_id, app_id, status, reviewer, comment, reviewed_at),
    )
    updated = connection.execute(
        "SELECT * FROM apps WHERE run_id = ? AND app_id = ?", (run_id, app_id)
    ).fetchone()
    return _serialise(updated)


def _store_run(
    rows: list[dict[str, Any]],
    outputs: list[dict[str, Any]],
    engine: str,
    model: str,
    threshold: float,
    review_all: bool,
    source: str,
) -> str:
    run_id = "run_" + uuid.uuid4().hex[:12]
    with db() as connection:
        connection.execute(
            "INSERT INTO runs (run_id, created_at, engine, model, threshold, review_all, source, total) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (run_id, _now(), engine, model, threshold, int(review_all), source, len(rows)),
        )
        for row, output in zip(rows, outputs):
            result = output["classification"]
            verifier = output["verifier"] or {}
            status, final_r, reasons = _gate(row, output, threshold, review_all)
            connection.execute(
                """
                INSERT INTO apps (
                    run_id, app_id, app_name, payload, ai_r, ai_confidence, ai_reasoning,
                    ai_risks, verifier_agrees, verifier_r, verifier_confidence,
                    verifier_concerns, final_r, status, review_reasons, error, guardrail
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    row["app_id"],
                    row["app_name"],
                    json.dumps(row, ensure_ascii=False),
                    result["primary_r"],
                    float(result["confidence_score"]),
                    result["reasoning"],
                    json.dumps(result["migration_risks"], ensure_ascii=False),
                    None if not verifier else int(bool(verifier.get("agrees"))),
                    verifier.get("suggested_r"),
                    float(verifier["confidence"]) if verifier.get("confidence") is not None else None,
                    json.dumps(verifier.get("concerns", []), ensure_ascii=False),
                    final_r,
                    status,
                    json.dumps(reasons, ensure_ascii=False),
                    output.get("error", ""),
                    int(bool(result.get("guardrail_applied"))),
                ),
            )
    return run_id


def _recent_runs(connection: sqlite3.Connection) -> list[dict[str, Any]]:
    runs = connection.execute(
        "SELECT * FROM runs ORDER BY created_at DESC LIMIT 25"
    ).fetchall()
    summaries = []
    for run in runs:
        try:
            summaries.append(_run_summary(connection, run["run_id"]))
        except HTTPException:
            continue
    return summaries


# --------------------------------------------------------------------------- #
# Dependency mapping
# --------------------------------------------------------------------------- #


def _run_apps_frame(connection: sqlite3.Connection, run_id: str) -> pd.DataFrame:
    """Applications in a run, with the final decision falling back to the AI one."""

    rows = connection.execute(
        "SELECT app_id, app_name, ai_r, ai_confidence, final_r "
        "FROM apps WHERE run_id = ? ORDER BY app_id",
        (run_id,),
    ).fetchall()
    if not rows:
        _run_summary(connection, run_id)  # raises 404 for an unknown run
        return pd.DataFrame()

    return pd.DataFrame(
        [
            {
                "app_id": row["app_id"],
                "app_name": row["app_name"],
                "final_r": row["final_r"] or row["ai_r"],
                "ai_r": row["ai_r"],
                "confidence_pct": int(round(float(row["ai_confidence"]) * 100)),
            }
            for row in rows
        ]
    )


def _dependency_edges_frame(
    connection: sqlite3.Connection, run_id: str
) -> pd.DataFrame:
    rows = connection.execute(
        "SELECT source_app_id, target_app_id, dependency_type, criticality, protocol, notes "
        "FROM dependency_edges WHERE run_id = ? ORDER BY source_app_id, target_app_id",
        (run_id,),
    ).fetchall()
    return pd.DataFrame(
        [dict(row) for row in rows],
        columns=[
            "source_app_id",
            "target_app_id",
            "dependency_type",
            "criticality",
            "protocol",
            "notes",
        ],
    )


def _store_dependencies(
    connection: sqlite3.Connection,
    run_id: str,
    raw: pd.DataFrame,
    source: str,
) -> dict[str, Any]:
    """Validate an edge list against the run and replace its stored edges."""

    apps = _run_apps_frame(connection, run_id)
    if apps.empty:
        raise HTTPException(status_code=422, detail="This run has no applications.")

    try:
        edges, stats = load_dependencies_frame(raw, apps["app_id"])
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    if edges.empty:
        raise HTTPException(
            status_code=422,
            detail=(
                "No valid dependency edges found. Each row needs a source_app_id and "
                "target_app_id that exist in this run."
            ),
        )

    known = {str(app_id) for app_id in apps["app_id"]}
    valid = edges[
        edges["source_app_id"].isin(known) & edges["target_app_id"].isin(known)
    ].copy()
    if valid.empty:
        raise HTTPException(
            status_code=422,
            detail=(
                "No dependency edges reference applications in this run. "
                "Unknown IDs: " + ", ".join(stats.get("unknown_app_ids", []))
            ),
        )
    if len(valid) != len(edges):
        stats["ignored_unknown_edges"] = int(len(edges) - len(valid))

    connection.execute("DELETE FROM dependency_edges WHERE run_id = ?", (run_id,))
    for edge in valid.to_dict("records"):
        connection.execute(
            "INSERT INTO dependency_edges "
            "(run_id, source_app_id, target_app_id, dependency_type, criticality, protocol, notes) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                run_id,
                edge["source_app_id"],
                edge["target_app_id"],
                edge.get("dependency_type", ""),
                edge.get("criticality", ""),
                edge.get("protocol", ""),
                edge.get("notes", ""),
            ),
        )
    connection.execute(
        "INSERT OR REPLACE INTO dependency_uploads (run_id, uploaded_at, source, stats) "
        "VALUES (?, ?, ?, ?)",
        (run_id, _now(), source, json.dumps(stats, ensure_ascii=False)),
    )
    return stats


def _build_dependency_report(
    connection: sqlite3.Connection, run_id: str
) -> dict[str, Any] | None:
    apps = _run_apps_frame(connection, run_id)
    edges = _dependency_edges_frame(connection, run_id)
    if apps.empty or edges.empty:
        return None

    report = build_dependency_report(apps, edges)
    report["apps"].attrs["direct_edges"] = report["direct_edges"]
    return report


def _sequence_records(frame: pd.DataFrame) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for row in frame.to_dict("records"):
        records.append(
            {
                "sequence": int(row["sequence"]),
                "app_id": str(row["app_id"]),
                "app_name": str(row["app_name"]),
                "final_r": str(row["final_r"]),
                "confidence_pct": int(row["confidence_pct"]),
                "dependency_level": int(row["dependency_level"]),
                "direct_dependencies": int(row["direct_dependencies"]),
                "direct_dependents": int(row["direct_dependents"]),
                "transitive_dependents": int(row["transitive_dependents"]),
                "cycle_member": bool(row["cycle_member"]),
                "retire_blocked": bool(row["retire_blocked"]),
            }
        )
    return records


def _dependency_payload(
    connection: sqlite3.Connection, run_id: str
) -> dict[str, Any] | None:
    report = _build_dependency_report(connection, run_id)
    if report is None:
        return None

    upload = connection.execute(
        "SELECT uploaded_at, source, stats FROM dependency_uploads WHERE run_id = ?",
        (run_id,),
    ).fetchone()

    summary = dict(report["summary"])
    summary["top_dependency_hubs"] = [
        {
            "app_id": str(hub["app_id"]),
            "app_name": str(hub["app_name"]),
            "transitive_dependents": int(hub["transitive_dependents"]),
        }
        for hub in summary["top_dependency_hubs"]
    ]
    summary["retire_blocked"] = [
        {
            "app_id": str(item["app_id"]),
            "app_name": str(item["app_name"]),
            "active_dependents": str(item["active_dependents"]),
        }
        for item in summary["retire_blocked"]
    ]

    stats: dict[str, Any] = {}
    if upload is not None:
        try:
            stats = json.loads(upload["stats"])
        except json.JSONDecodeError:
            stats = {}

    return {
        "run_id": run_id,
        "present": True,
        "uploaded_at": upload["uploaded_at"] if upload else None,
        "source": upload["source"] if upload else "",
        "stats": stats,
        "summary": summary,
        "sequence": _sequence_records(report["apps"]),
    }


# --------------------------------------------------------------------------- #
# JSON API
# --------------------------------------------------------------------------- #


@app.get("/")
def index() -> JSONResponse:
    return JSONResponse(
        {
            "service": "7 Rs review service",
            "status": "ok",
            "review_queue": "/review",
            "docs": "/docs",
            "health": "/v1/health",
        }
    )


@app.get("/v1/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "database": str(DB_PATH),
        "engine_default": "demo",
        "live_key_configured": bool(LLM_KEY),
        "api_key_required": bool(API_KEY),
    }


@app.get("/v1/runs", dependencies=[Depends(require_key)])
def list_runs() -> list[dict[str, Any]]:
    with db() as connection:
        return _recent_runs(connection)


@app.get("/v1/runs/{run_id}", dependencies=[Depends(require_key)])
def get_run(run_id: str) -> dict[str, Any]:
    with db() as connection:
        return _run_summary(connection, run_id)


@app.get("/v1/runs/{run_id}/apps", dependencies=[Depends(require_key)])
def list_apps(run_id: str, status: str | None = None) -> list[dict[str, Any]]:
    with db() as connection:
        rows = connection.execute(
            "SELECT * FROM apps WHERE run_id = ? ORDER BY app_id", (run_id,)
        ).fetchall()
        if not rows:
            _run_summary(connection, run_id)
        items = [_serialise(row) for row in rows]
    if status:
        items = [item for item in items if item["status"] == status]
    return items


@app.post("/v1/runs", dependencies=[Depends(require_key)])
def create_run(request: RunRequest) -> dict[str, Any]:
    engine = request.engine.strip().lower()
    if engine not in {"demo", "live"}:
        raise HTTPException(status_code=422, detail="engine must be 'demo' or 'live'")
    if engine == "live" and not LLM_KEY:
        raise HTTPException(
            status_code=400,
            detail="Live engine selected but no R_LLM_API_KEY/OPENAI_API_KEY is configured on the service.",
        )
    if not request.apps:
        raise HTTPException(status_code=422, detail="apps must contain at least one row")

    try:
        rows = _canonical_rows(request.apps)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    model = request.model or (LLM_MODEL if engine == "live" else "rules")
    outputs = _classify_rows(
        rows,
        engine=engine,
        model=model,
        base_url=request.base_url or (LLM_BASE or None),
        verify=request.verify,
    )
    run_id = _store_run(
        rows,
        outputs,
        engine=engine,
        model=model,
        threshold=request.threshold,
        review_all=request.review_all,
        source=request.source,
    )
    with db() as connection:
        return _run_summary(connection, run_id)


@app.post("/v1/runs/csv", dependencies=[Depends(require_key)])
async def create_run_csv(
    request: Request,
    engine: str = "demo",
    threshold: float = DEFAULT_THRESHOLD,
    review_all: bool = False,
    verify: bool = True,
    source: str = "csv-upload",
) -> dict[str, Any]:
    raw = await request.body()
    if not raw:
        raise HTTPException(status_code=422, detail="Empty CSV body")
    try:
        frame = pd.read_csv(io.StringIO(raw.decode("utf-8-sig")), keep_default_na=False)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=422, detail=f"Could not parse CSV: {exc}") from exc
    try:
        mapped, mapping = map_frame(frame)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    engine = engine.strip().lower()
    if engine == "live" and not LLM_KEY:
        raise HTTPException(status_code=400, detail="Live engine selected but no LLM key is configured.")
    if engine not in {"demo", "live"}:
        raise HTTPException(status_code=422, detail="engine must be 'demo' or 'live'")

    rows = frame_to_records(mapped)
    model = LLM_MODEL if engine == "live" else "rules"
    outputs = _classify_rows(rows, engine, model, LLM_BASE or None, verify)
    run_id = _store_run(rows, outputs, engine, model, threshold, review_all, source)
    with db() as connection:
        summary = _run_summary(connection, run_id)
    summary["mapping"] = mapping
    return summary


@app.post("/v1/runs/{run_id}/dependencies", dependencies=[Depends(require_key)])
async def upload_dependencies(
    run_id: str,
    request: Request,
    source: str = "api",
) -> dict[str, Any]:
    """Upload or replace the dependency edge list for a run.

    Accepts a CSV body (common source/target header aliases are mapped) or a JSON
    body of the form ``{"edges": [{"source_app_id": ..., "target_app_id": ...}]}``.
    """

    raw = await request.body()
    if not raw:
        raise HTTPException(status_code=422, detail="Empty dependency payload.")

    content_type = request.headers.get("content-type", "")
    try:
        if "json" in content_type:
            payload = json.loads(raw.decode("utf-8"))
            records = payload.get("edges", payload) if isinstance(payload, dict) else payload
            if not isinstance(records, list):
                raise ValueError("JSON body must be a list of edges or {'edges': [...]}")
            frame = pd.DataFrame(records)
        else:
            frame = pd.read_csv(
                io.StringIO(raw.decode("utf-8-sig")), keep_default_na=False
            )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=422, detail=f"Could not parse dependency payload: {exc}"
        ) from exc

    with db() as connection:
        _store_dependencies(connection, run_id, frame, source)
        result = _dependency_payload(connection, run_id)

    return result or {"run_id": run_id, "present": False}


@app.get("/v1/runs/{run_id}/dependencies", dependencies=[Depends(require_key)])
def get_dependencies(run_id: str) -> dict[str, Any]:
    with db() as connection:
        result = _dependency_payload(connection, run_id)
    if result is None:
        raise HTTPException(
            status_code=404,
            detail=f"No dependency edges uploaded for {run_id}.",
        )
    return result


def _dependency_csv_response(run_id: str) -> Response:
    with db() as connection:
        report = _build_dependency_report(connection, run_id)
        if report is None:
            _run_summary(connection, run_id)
            raise HTTPException(
                status_code=404,
                detail=f"No dependency edges uploaded for {run_id}.",
            )
        text = report["apps"].to_csv(index=False)

    return Response(
        content="\ufeff" + text,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{run_id}_dependency_report.csv"'
        },
    )


def _dependency_map_response(run_id: str) -> HTMLResponse:
    with db() as connection:
        report = _build_dependency_report(connection, run_id)
        if report is None:
            _run_summary(connection, run_id)
            raise HTTPException(
                status_code=404,
                detail=f"No dependency edges uploaded for {run_id}.",
            )
        html_text = render_graph_html(
            report["apps"],
            f"Application dependency map · {run_id}",
            edges=report["direct_edges"],
        )
    return HTMLResponse(html_text)


@app.get("/v1/runs/{run_id}/dependencies/export", dependencies=[Depends(require_key)])
def export_dependencies(run_id: str) -> Response:
    return _dependency_csv_response(run_id)


@app.get("/review/{run_id}/dependencies/export")
def review_export_dependencies(run_id: str) -> Response:
    return _dependency_csv_response(run_id)


@app.get("/v1/runs/{run_id}/dependencies/map", response_class=HTMLResponse)
def dependency_map(run_id: str) -> HTMLResponse:
    return _dependency_map_response(run_id)


@app.get("/review/{run_id}/dependencies/map", response_class=HTMLResponse)
def review_dependency_map(run_id: str) -> HTMLResponse:
    return _dependency_map_response(run_id)


@app.post("/v1/runs/{run_id}/apps/{app_id}/review", dependencies=[Depends(require_key)])
def review_application(run_id: str, app_id: str, request: ReviewRequest) -> dict[str, Any]:
    with db() as connection:
        return _apply_review(connection, run_id, app_id, request.decision, request.reviewer, request.comment)


def _export_rows(connection: sqlite3.Connection, run_id: str, include_pending: bool) -> list[dict[str, Any]]:
    rows = connection.execute(
        "SELECT * FROM apps WHERE run_id = ? ORDER BY app_id", (run_id,)
    ).fetchall()
    if not rows:
        _run_summary(connection, run_id)
    items = [_serialise(row) for row in rows]
    if not include_pending:
        items = [item for item in items if item["status"] != "pending_review"]
    return items


@app.get("/v1/runs/{run_id}/export", dependencies=[Depends(require_key)])
def export_run(run_id: str, include_pending: bool = False) -> Response:
    return _reviewed_csv_response(run_id, include_pending)


@app.get("/review/{run_id}/export")
def review_export(run_id: str, include_pending: bool = False) -> Response:
    return _reviewed_csv_response(run_id, include_pending)


def _reviewed_csv_response(run_id: str, include_pending: bool) -> Response:
    with db() as connection:
        items = _export_rows(connection, run_id, include_pending)

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "app_id",
            "app_name",
            "ai_r",
            "ai_confidence_pct",
            "verifier_r",
            "verifier_agrees",
            "final_r",
            "status",
            "guardrail",
            "reviewer",
            "reviewed_at",
            "review_comment",
            "review_reasons",
            "reasoning",
            "migration_risks",
        ]
    )
    for item in items:
        writer.writerow(
            [
                item["app_id"],
                item["app_name"],
                item["ai_r"],
                item["ai_confidence_pct"],
                item.get("verifier_r") or "",
                "" if item.get("verifier_agrees") is None else str(item["verifier_agrees"]).lower(),
                item.get("final_r") or "",
                item["status"],
                str(item["guardrail"]).lower(),
                item.get("reviewer") or "",
                item.get("reviewed_at") or "",
                item.get("comment") or "",
                " | ".join(item.get("review_reasons", [])),
                item.get("ai_reasoning") or "",
                " | ".join(item.get("ai_risks", [])),
            ]
        )

    filename = f"{run_id}_7rs_reviewed.csv"
    return Response(
        content=buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# --------------------------------------------------------------------------- #
# Review UI
# --------------------------------------------------------------------------- #

_CSS = """
:root { color-scheme: light; }
* { box-sizing: border-box; }
body { margin: 0; font-family: Inter, Segoe UI, Arial, sans-serif; background: #f5f7fb; color: #0f172a; }
header { background: #0f172a; color: #fff; padding: 18px 28px; }
header h1 { margin: 0; font-size: 1.15rem; letter-spacing: .2px; }
header a { color: #c7d2fe; text-decoration: none; font-size: .85rem; }
main { max-width: 1080px; margin: 24px auto 60px; padding: 0 20px; }
.card { background: #fff; border: 1px solid #e2e8f0; border-radius: 12px; padding: 18px 20px; margin-bottom: 16px; }
.card h2 { margin: 0 0 4px; font-size: 1rem; }
.muted { color: #64748b; font-size: .82rem; }
.facts { display: grid; grid-template-columns: repeat(2, minmax(0,1fr)); gap: 6px 18px; font-size: .83rem; margin: 12px 0; }
.facts span b { color: #334155; }
.decision { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin: 10px 0; }
.chip { display: inline-block; padding: 3px 10px; border-radius: 999px; font-size: .78rem; font-weight: 600; }
.reason { background: #fff7ed; border: 1px solid #fed7aa; color: #9a3412; padding: 8px 10px; border-radius: 8px; font-size: .8rem; margin: 10px 0; }
.risk { font-size: .8rem; color: #475569; margin: 2px 0 2px 16px; }
form.review { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin-top: 12px; padding-top: 12px; border-top: 1px dashed #e2e8f0; }
select, input[type=text] { padding: 7px 9px; border: 1px solid #cbd5e1; border-radius: 7px; font: inherit; font-size: .83rem; }
button { padding: 8px 14px; border: 0; border-radius: 7px; background: #2563eb; color: #fff; font-weight: 600; font-size: .83rem; cursor: pointer; }
button:hover { background: #1d4ed8; }
table { width: 100%; border-collapse: collapse; font-size: .82rem; }
th, td { text-align: left; padding: 8px 10px; border-bottom: 1px solid #eef2f7; }
th { color: #64748b; font-weight: 600; font-size: .74rem; text-transform: uppercase; letter-spacing: .4px; }
.count { display: inline-block; background: #eef2ff; color: #3730a3; border-radius: 999px; padding: 2px 9px; font-size: .75rem; margin-left: 6px; }
.empty { text-align: center; color: #64748b; padding: 30px; }
"""


def _page(title: str, body: str) -> HTMLResponse:
    return HTMLResponse(
        f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title><style>{_CSS}</style></head>
<body>
<header><h1>7 Rs Review Queue</h1><a href="/review">All runs</a></header>
<main>{body}</main>
</body></html>"""
    )


def _chip(r_pattern: str) -> str:
    meta = R_META.get(r_pattern, {})
    color = meta.get("color", "#475569")
    soft = meta.get("soft", "#e2e8f0")
    return f'<span class="chip" style="background:{soft};color:{color};">{html.escape(r_pattern)}</span>'


@app.get("/review", response_class=HTMLResponse)
def review_index() -> HTMLResponse:
    with db() as connection:
        runs = _recent_runs(connection)
    if not runs:
        return _page("Review queue", '<div class="card empty">No runs yet. Submit a CSV from your tool first.</div>')

    rows = "".join(
        f"""<tr>
<td><a href="/review/{run['run_id']}">{run['run_id']}</a></td>
<td>{html.escape(run['engine'])}</td>
<td>{run['total']}</td>
<td>{run['counts']['auto_approved']}</td>
<td><b>{run['counts']['pending_review']}</b></td>
<td>{run['counts']['approved'] + run['counts']['overridden']}</td>
<td class="muted">{html.escape(run['created_at'])}</td>
</tr>"""
        for run in runs
    )
    return _page(
        "Review queue",
        f"""<div class="card"><h2>Recent runs</h2>
<p class="muted">Approve or override classifications before they are exported.</p>
<table><thead><tr><th>Run</th><th>Engine</th><th>Apps</th><th>Auto-approved</th><th>Pending</th><th>Reviewed</th><th>Created</th></tr></thead>
<tbody>{rows}</tbody></table></div>""",
    )


def _review_card(
    item: dict[str, Any],
    run_id: str,
    impact: dict[str, Any] | None = None,
) -> str:
    payload = item.get("payload", {})
    verifier = ""
    if item.get("verifier_r") is not None:
        agrees = item.get("verifier_agrees")
        verdict = "agrees" if agrees else "disagrees"
        concerns = "".join(
            f'<div class="risk">• {html.escape(str(concern))}</div>'
            for concern in item.get("verifier_concerns", [])
        )
        verifier = f"""<div class="muted">Verifier agent: <b>{verdict}</b> · suggests {html.escape(str(item.get('verifier_r')))} · {item.get('verifier_confidence_pct', '?')}%</div>{concerns}"""
    elif item.get("guardrail"):
        verifier = '<div class="muted">Verifier agent: skipped (deterministic guardrail).</div>'

    risks = "".join(
        f'<div class="risk">• {html.escape(str(risk))}</div>' for risk in item.get("ai_risks", [])
    )
    reasons = "".join(
        f'<div class="risk">• {html.escape(str(reason))}</div>' for reason in item.get("review_reasons", [])
    )
    error = ""
    if item.get("error"):
        error = f'<div class="reason"><b>Agent error:</b> {html.escape(item["error"])}</div>'

    options = "".join(
        f'<option value="{pattern}"{" selected" if pattern == item["ai_r"] else ""}>{pattern}</option>'
        for pattern in SEVEN_RS
    )

    facts = [
        ("OS", payload.get("os")),
        ("Tech", payload.get("tech_stack")),
        ("Database", payload.get("database")),
        ("Hosting", payload.get("hosting_env")),
        ("CPU", f"{payload.get('avg_cpu_pct')}%" if payload.get("avg_cpu_pct") not in (None, "") else "unknown"),
        ("Users (90d)", payload.get("active_users_90d") if payload.get("active_users_90d") not in (None, "") else "unknown"),
        ("Compliance", payload.get("compliance_notes") or "none"),
        ("Context", payload.get("business_context") or "not supplied"),
    ]
    facts_html = "".join(
        f"<span><b>{label}:</b> {html.escape(str(value))}</span>" for label, value in facts
    )

    impact_html = ""
    if impact:
        direct = int(impact.get("direct_dependencies", 0))
        dependents = int(impact.get("transitive_dependents", 0))
        if direct or dependents:
            impact_html = (
                f'<div class="muted">Dependency impact: depends on {direct} app(s) · '
                f"{dependents} app(s) depend on this service (blast radius)</div>"
            )
        if impact.get("retire_blocked"):
            impact_html += (
                '<div class="reason"><b>Retirement blocked:</b> active applications '
                "still depend on this service.</div>"
            )

    return f"""<div class="card">
<h2>{html.escape(item['app_id'])} · {html.escape(item['app_name'])}</h2>
<div class="muted">AI confidence {item['ai_confidence_pct']}%</div>
<div class="decision">{_chip(item['ai_r'])}<span class="muted">AI recommendation</span></div>
<div class="facts">{facts_html}</div>
<div class="muted"><b>Reasoning:</b> {html.escape(item['ai_reasoning'])}</div>
<div style="margin-top:10px;">{risks}</div>
{impact_html}
{verifier}
{error}
<div class="reason"><b>Needs human review:</b>{reasons}</div>
<form class="review" method="post" action="/review/{run_id}/{html.escape(item['app_id'])}">
  <select name="decision">{options}</select>
  <input type="text" name="reviewer" placeholder="Reviewer name" required>
  <input type="text" name="comment" placeholder="Reason / note (optional)" style="flex:1;min-width:200px;">
  <button type="submit">Save decision</button>
</form>
</div>"""


def _dependency_panel(run_id: str, dependency: dict[str, Any] | None) -> str:
    action = "Replace" if dependency else "Upload"
    upload_form = f"""<form class="review" method="post" action="/review/{run_id}/dependencies" enctype="multipart/form-data">
  <input type="file" name="file" accept=".csv" required>
  <button type="submit">{action} dependency CSV</button>
</form>"""

    if dependency is None:
        return f"""<div class="card">
<h2>Dependencies</h2>
<p class="muted">Upload an edge list to sequence the migration and find applications
that block a retirement. Required columns: <b>source_app_id</b> and
<b>target_app_id</b> (the source depends on the target). Optional:
dependency_type, criticality, protocol, notes.</p>
{upload_form}
</div>"""

    summary = dependency["summary"]
    sequence = dependency["sequence"]
    stats = dependency.get("stats", {})

    hubs = "".join(
        f'<div class="risk">• {html.escape(hub["app_id"])} · {html.escape(hub["app_name"])} — '
        f'{hub["transitive_dependents"]} dependent app(s)</div>'
        for hub in summary.get("top_dependency_hubs", [])
        if hub["transitive_dependents"]
    ) or '<div class="muted">No dependencies recorded between applications yet.</div>'

    blocked = "".join(
        f'<div class="risk">• {html.escape(item["app_id"])} · {html.escape(item["app_name"])} '
        f'is blocked by {html.escape(item["active_dependents"])}</div>'
        for item in summary.get("retire_blocked", [])
    )
    blocked_html = (
        f'<div class="reason"><b>Retirements blocked by active dependents:</b>{blocked}</div>'
        if blocked
        else ""
    )

    rows = "".join(
        f"""<tr>
<td>{row['sequence']}</td>
<td>{html.escape(row['app_id'])} · {html.escape(row['app_name'])}</td>
<td>{_chip(row['final_r'])}</td>
<td>{row['dependency_level']}</td>
<td>{row['transitive_dependents']}</td>
<td>{"yes" if row['retire_blocked'] else ""}</td>
</tr>"""
        for row in sequence
    )

    unknown = stats.get("unknown_app_ids") or []
    ignored = stats.get("ignored_unknown_edges") or 0
    notices = []
    if ignored:
        notices.append(
            f"{ignored} edge(s) ignored because they referenced applications outside this run."
        )
    if unknown:
        notices.append("Unknown application IDs: " + ", ".join(unknown))
    unknown_html = (
        '<div class="reason"><b>Dependency cleanup:</b> '
        + html.escape(" ".join(notices))
        + "</div>"
        if notices
        else ""
    )

    return f"""<div class="card">
<h2>Dependencies <span class="count">{summary['total_dependencies']} edges</span></h2>
<p class="muted">Applications: {summary['total_apps']} · Dependencies: {summary['total_dependencies']} ·
Cycles: {summary['cycle_count']} · Max dependency level: {summary['max_dependency_level']} ·
Uploaded: {html.escape(str(dependency.get('uploaded_at') or 'unknown'))}</p>
<p class="muted"><a href="/review/{run_id}/dependencies/map" target="_blank" rel="noopener">Open dependency graph</a>
 · <a href="/review/{run_id}/dependencies/export">Download dependency report</a></p>
<h2 style="margin-top:14px;">Most depended-on applications</h2>
{hubs}
{blocked_html}
{unknown_html}
<h2 style="margin-top:14px;">Dependency-safe sequence</h2>
<table><thead><tr><th>#</th><th>Application</th><th>Decision</th><th>Level</th><th>Blast radius</th><th>Retire blocked</th></tr></thead>
<tbody>{rows}</tbody></table>
{upload_form}
</div>"""


@app.get("/review/{run_id}", response_class=HTMLResponse)
def review_run(run_id: str) -> HTMLResponse:
    with db() as connection:
        summary = _run_summary(connection, run_id)
        rows = connection.execute(
            "SELECT * FROM apps WHERE run_id = ? ORDER BY app_id", (run_id,)
        ).fetchall()
        dependency = _dependency_payload(connection, run_id)
    items = [_serialise(row) for row in rows]
    pending = [item for item in items if item["status"] == "pending_review"]
    reviewed = [item for item in items if item["status"] != "pending_review"]
    impacts = {
        row["app_id"]: row for row in (dependency or {}).get("sequence", [])
    }

    pending_html = "".join(
        _review_card(item, run_id, impacts.get(item["app_id"])) for item in pending
    )
    if not pending_html:
        pending_html = '<div class="card empty">Nothing pending. Every application has a final decision.</div>'

    reviewed_rows = "".join(
        f"""<tr><td>{html.escape(item['app_id'])}</td><td>{html.escape(item['app_name'])}</td>
<td>{html.escape(item['ai_r'])}</td><td>{_chip(item.get('final_r') or '')}</td>
<td>{html.escape(item['status'])}</td><td>{html.escape(item.get('reviewer') or '—')}</td>
<td class="muted">{html.escape(item.get('reviewed_at') or '')}</td></tr>"""
        for item in reviewed
    )
    reviewed_table = (
        f"""<div class="card"><h2>Decided</h2>
<table><thead><tr><th>ID</th><th>Application</th><th>AI</th><th>Final</th><th>Status</th><th>Reviewer</th><th>When</th></tr></thead>
<tbody>{reviewed_rows}</tbody></table>
<p style="margin-top:12px;"><a href="/review/{run_id}/export">Download reviewed CSV</a></p></div>"""
        if reviewed_rows
        else ""
    )

    body = f"""<div class="card">
<h2>Run {html.escape(run_id)} <span class="count">{summary['pending']} pending</span></h2>
<p class="muted">Engine: {html.escape(summary['engine'])} · Model: {html.escape(summary['model'])} ·
Auto-approval threshold: {summary['threshold'] * 100:.0f}% · Total: {summary['total']} ·
Auto-approved: {summary['counts']['auto_approved']} · Reviewed: {summary['counts']['approved'] + summary['counts']['overridden']}</p>
</div>
{_dependency_panel(run_id, dependency)}
{pending_html}
{reviewed_table}"""
    return _page(f"Review {run_id}", body)


@app.post("/review/{run_id}/dependencies", response_class=HTMLResponse)
async def review_upload_dependencies(
    run_id: str,
    file: UploadFile = File(...),
) -> RedirectResponse:
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=422, detail="Empty dependency file.")

    try:
        frame = pd.read_csv(
            io.StringIO(raw.decode("utf-8-sig")), keep_default_na=False
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=422, detail=f"Could not parse CSV: {exc}") from exc

    with db() as connection:
        _store_dependencies(
            connection, run_id, frame, source=f"upload:{file.filename or 'csv'}"
        )
    return RedirectResponse(url=f"/review/{run_id}", status_code=303)


@app.post("/review/{run_id}/{app_id}", response_class=HTMLResponse)
def review_submit(
    run_id: str,
    app_id: str,
    decision: str = Form(...),
    reviewer: str = Form(...),
    comment: str = Form(""),
) -> RedirectResponse:
    with db() as connection:
        _apply_review(connection, run_id, app_id, decision, reviewer, comment)
    return RedirectResponse(url=f"/review/{run_id}", status_code=303)
