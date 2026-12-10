"""Command-line client for the 7 Rs review service.

Typical use from your discovery tool::

    # 1. start the service (once)
    python r_client.py serve

    # 2. classify a discovery CSV (demo engine needs no API key)
    python r_client.py classify inventory.csv --threshold 0.9

    # 2b. see exactly why one row scored the way it did (no service needed)
    python r_client.py explain inventory.csv --app-id APP-002

    # 3. see what needs a human decision
    python r_client.py pending run_abc123

    # 4. record a decision
    python r_client.py review run_abc123 APP-014 --decision Rehost \
        --reviewer "A. Architect" --comment "Validated against CMDB"

    # 5. download only decided rows
    python r_client.py export run_abc123 --out approved.csv

Configuration (environment variables):

    R_SERVICE_URL   base URL of the service (default http://127.0.0.1:8000)
    R_API_KEY       optional shared secret sent as X-API-Key
    R_LLM_API_KEY   provider key used by the service for the live agent engine
    R_LLM_BASE_URL  optional OpenAI-compatible gateway base URL
    R_LLM_MODEL     model name for the live engine
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import textwrap
from pathlib import Path
from typing import Any

import httpx
import pandas as pd

try:  # optional: honour a local .env when the CLI is run directly
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # pragma: no cover - python-dotenv is optional at runtime
    pass

from classifier import explain_row
from discovery_schema import frame_to_records, map_frame

DEFAULT_URL = os.getenv("R_SERVICE_URL", "http://127.0.0.1:8000").rstrip("/")
API_KEY = os.getenv("R_API_KEY", "")


def _client(timeout: float = 120.0) -> httpx.Client:
    headers = {"X-API-Key": API_KEY} if API_KEY else {}
    return httpx.Client(base_url=DEFAULT_URL, headers=headers, timeout=timeout)


def _fail(response: httpx.Response) -> None:
    try:
        detail = response.json().get("detail", response.text)
    except Exception:  # noqa: BLE001
        detail = response.text
    print(f"Error {response.status_code}: {detail}", file=sys.stderr)
    raise SystemExit(1)


def _print_run(summary: dict[str, Any]) -> None:
    counts = summary.get("counts", {})
    print(f"Run:        {summary['run_id']}")
    print(f"Engine:     {summary.get('engine')} ({summary.get('model')})")
    print(f"Apps:       {summary.get('total')}")
    print(f"Auto:       {counts.get('auto_approved', 0)}")
    print(f"Pending:    {counts.get('pending_review', 0)}")
    print(f"Reviewed:   {counts.get('approved', 0) + counts.get('overridden', 0)}")
    print(f"Review UI:  {DEFAULT_URL}{summary.get('review_url', '/review')}")


def _print_dependencies(payload: dict[str, Any]) -> None:
    summary = payload["summary"]
    stats = payload.get("stats", {})
    print(f"Run:        {payload['run_id']}")
    print(f"Edges:      {summary['total_dependencies']}")
    print(f"Apps:       {summary['total_apps']}")
    print(f"Cycles:     {summary['cycle_count']}")
    print(f"Max level:  {summary['max_dependency_level']}")
    if stats.get("unknown_app_ids"):
        print(f"Unknown IDs ignored: {', '.join(stats['unknown_app_ids'])}")
    hubs = [hub for hub in summary.get("top_dependency_hubs", []) if hub["transitive_dependents"]]
    if hubs:
        print("Most depended-on:")
        for hub in hubs:
            print(f"  {hub['app_id']:10s} {hub['app_name'][:38]:38s} {hub['transitive_dependents']:3d} dependent(s)")
    for item in summary.get("retire_blocked", []):
        print(
            f"BLOCKED:    {item['app_id']} {item['app_name']} "
            f"(active dependents: {item['active_dependents']})"
        )
    print()
    print(f"{'#':>3}  {'App':10s} {'Decision':10s} {'Level':>5} {'Blast':>5}  Retire blocked")
    for row in payload["sequence"]:
        print(
            f"{row['sequence']:3d}  {row['app_id']:10s} {row['final_r']:10s} "
            f"{row['dependency_level']:5d} {row['transitive_dependents']:5d}  "
            f"{'yes' if row['retire_blocked'] else ''}"
        )


def _upload_edges(client: httpx.Client, run_id: str, path: Path) -> dict[str, Any]:
    response = client.post(
        f"/v1/runs/{run_id}/dependencies",
        params={"source": "cli"},
        content=path.read_bytes(),
        headers={"Content-Type": "text/csv"},
    )
    if response.status_code != 200:
        _fail(response)
    return response.json()


def cmd_health(_: argparse.Namespace) -> None:
    with _client(10) as client:
        response = client.get("/v1/health")
        if response.status_code != 200:
            _fail(response)
        print(response.json())


def cmd_serve(args: argparse.Namespace) -> None:
    import uvicorn

    uvicorn.run(
        "r_service:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        log_level="info",
    )


def _parse_mapping(pairs: list[str]) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for pair in pairs:
        if "=" not in pair:
            raise SystemExit(
                f"Invalid --map value {pair!r}; expected TARGET=SOURCE "
                "(for example --map app_id=\"CI Number\")."
            )
        target, source = pair.split("=", 1)
        mapping[target.strip()] = source.strip()
    return mapping


def cmd_classify(args: argparse.Namespace) -> None:
    path = Path(args.csv)
    if not path.exists():
        raise SystemExit(f"CSV not found: {path}")

    with _client(900) as client:
        if args.map:
            raw = pd.read_csv(path, encoding="utf-8-sig", keep_default_na=False)
            mapped, mapping = map_frame(raw, _parse_mapping(args.map))
            response = client.post(
                "/v1/runs",
                json={
                    "apps": frame_to_records(mapped),
                    "engine": args.engine,
                    "threshold": args.threshold,
                    "review_all": args.review_all,
                    "verify": not args.no_verify,
                    "source": args.source,
                },
            )
            if response.status_code != 200:
                _fail(response)
            summary = response.json()
            print(f"Columns mapped: {mapping['matched_columns']}")
            if mapping.get("added_columns"):
                print(f"Columns defaulted: {mapping['added_columns']}")
        else:
            params = {
                "engine": args.engine,
                "threshold": args.threshold,
                "review_all": str(args.review_all).lower(),
                "verify": str(not args.no_verify).lower(),
                "source": args.source,
            }
            response = client.post(
                "/v1/runs/csv",
                params=params,
                content=path.read_bytes(),
            )
            if response.status_code != 200:
                _fail(response)
            summary = response.json()

        if args.edges:
            edges = Path(args.edges)
            if not edges.exists():
                raise SystemExit(f"Dependency file not found: {edges}")
            payload = _upload_edges(client, summary["run_id"], edges)

    _print_run(summary)
    if args.edges:
        print()
        _print_dependencies(payload)
    if args.json:
        print()
        print(response.text)


def _print_explanation(payload: dict[str, Any]) -> None:
    print(f"{payload['app_id']}  {payload['app_name']}")
    print()

    if payload["guardrail"]:
        print("Guardrail   Retire at 99%")
        print("            0 active users and <=2% CPU, so scoring is skipped and no model is called.")
        print("            Only a compliance scope can still route this to a human.")
        print()
        print(payload["reasoning"])
        return

    scores = payload["scores"]
    confidence = payload["confidence_score"]
    print(f"Decision    {payload['winner']} at {int(round(confidence * 100))}%")
    print(f"Runner-up   {payload['runner_up']} at {scores[payload['runner_up']]:.2f}")
    print(f"Margin      {payload['margin']:.2f}")
    if payload["missing"]:
        print(f"Missing     {', '.join(payload['missing'])} — confidence capped at 70%")
    print()

    print("Scores (prior included)")
    width = max(len(name) for name in scores)
    for name, score in scores.items():
        print(f"  {name:<{width}}  {score:6.2f}")
        for item in payload["contributions"][name]:
            prefix = f"      +{item['weight']:.2f}  "
            print(
                textwrap.fill(
                    item["note"],
                    width=96,
                    initial_indent=prefix,
                    subsequent_indent=" " * len(prefix),
                )
            )

    print()
    print("Risks")
    for risk in payload["migration_risks"][:4]:
        print(textwrap.fill(risk, width=96, initial_indent="  - ", subsequent_indent="    "))


def cmd_explain(args: argparse.Namespace) -> None:
    path = Path(args.csv)
    if not path.exists():
        raise SystemExit(f"CSV not found: {path}")

    raw = pd.read_csv(path, encoding="utf-8-sig", keep_default_na=False)
    mapped, _ = map_frame(raw, _parse_mapping(args.map))
    app_ids = mapped["app_id"].astype(str)

    if args.app_id not in set(app_ids):
        known = ", ".join(list(app_ids)[:12]) or "(none)"
        raise SystemExit(f"app_id {args.app_id!r} not found in {path.name}. Known ids: {known}")

    row = mapped.loc[app_ids == args.app_id].iloc[0]
    payload = explain_row(row.to_dict())

    if args.json:
        print(json.dumps(payload, indent=2))
        return
    _print_explanation(payload)


def cmd_runs(_: argparse.Namespace) -> None:
    with _client() as client:
        response = client.get("/v1/runs")
        if response.status_code != 200:
            _fail(response)
        for run in response.json():
            counts = run.get("counts", {})
            print(
                f"{run['run_id']}  {run['created_at']}  {run['engine']:5s}  "
                f"total={run['total']:3d}  auto={counts.get('auto_approved', 0):3d}  "
                f"pending={counts.get('pending_review', 0):3d}"
            )


def cmd_pending(args: argparse.Namespace) -> None:
    with _client() as client:
        response = client.get(f"/v1/runs/{args.run}/apps", params={"status": "pending_review"})
        if response.status_code != 200:
            _fail(response)
        items = response.json()

    if not items:
        print("Nothing pending for this run.")
        return
    for item in items:
        reasons = "; ".join(item.get("review_reasons", []))
        print(
            f"{item['app_id']:10s} {item['app_name'][:38]:38s} "
            f"AI={item['ai_r']:10s} {item['ai_confidence_pct']:3d}%  [{reasons}]"
        )


def cmd_review(args: argparse.Namespace) -> None:
    payload = {
        "decision": args.decision,
        "reviewer": args.reviewer,
        "comment": args.comment or "",
    }
    with _client() as client:
        response = client.post(
            f"/v1/runs/{args.run}/apps/{args.app_id}/review", json=payload
        )
        if response.status_code != 200:
            _fail(response)
        item = response.json()
    print(
        f"{item['app_id']} -> {item['final_r']} ({item['status']}) "
        f"by {item['reviewer']} at {item['reviewed_at']}"
    )


def cmd_export(args: argparse.Namespace) -> None:
    with _client() as client:
        response = client.get(
            f"/v1/runs/{args.run}/export",
            params={"include_pending": str(args.include_pending).lower()},
        )
        if response.status_code != 200:
            _fail(response)
    out = Path(args.out)
    out.write_bytes(response.content)
    print(f"Wrote {out.resolve()} ({len(response.content):,} bytes)")


def cmd_deps(args: argparse.Namespace) -> None:
    with _client(300) as client:
        if args.edges:
            path = Path(args.edges)
            if not path.exists():
                raise SystemExit(f"Dependency file not found: {path}")
            payload = _upload_edges(client, args.run, path)
        else:
            response = client.get(f"/v1/runs/{args.run}/dependencies")
            if response.status_code != 200:
                _fail(response)
            payload = response.json()
    _print_dependencies(payload)
    print(f"Review UI: {DEFAULT_URL}/review/{args.run}")
    print(f"Graph:     {DEFAULT_URL}/v1/runs/{args.run}/dependencies/map")


def cmd_deps_export(args: argparse.Namespace) -> None:
    with _client() as client:
        response = client.get(f"/v1/runs/{args.run}/dependencies/export")
        if response.status_code != 200:
            _fail(response)
    out = Path(args.out)
    out.write_bytes(response.content)
    print(f"Wrote {out.resolve()} ({len(response.content):,} bytes)")


def cmd_deps_map(args: argparse.Namespace) -> None:
    with _client() as client:
        response = client.get(f"/v1/runs/{args.run}/dependencies/map")
        if response.status_code != 200:
            _fail(response)
    out = Path(args.out)
    out.write_text(response.text, encoding="utf-8")
    print(f"Wrote {out.resolve()} ({len(response.content):,} bytes)")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="7 Rs classification + human review client",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    health = sub.add_parser("health", help="check that the service is reachable")
    health.set_defaults(func=cmd_health)

    serve = sub.add_parser("serve", help="run the service locally")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--reload", action="store_true")
    serve.set_defaults(func=cmd_serve)

    classify = sub.add_parser("classify", help="submit a discovery CSV")
    classify.add_argument("csv")
    classify.add_argument("--engine", choices=["demo", "live"], default="demo")
    classify.add_argument("--threshold", type=float, default=0.9)
    classify.add_argument("--review-all", action="store_true")
    classify.add_argument("--no-verify", action="store_true", help="skip the verifier agent")
    classify.add_argument("--source", default="cli")
    classify.add_argument("--json", action="store_true", help="also print raw JSON")
    classify.add_argument("--edges", help="optional dependency CSV to attach to the run")
    classify.add_argument(
        "--map",
        action="append",
        default=[],
        metavar="TARGET=SOURCE",
        help="map a source header onto a schema field, e.g. --map app_id=\"CI Number\"",
    )
    classify.set_defaults(func=cmd_classify)

    runs = sub.add_parser("runs", help="list recent runs")
    runs.set_defaults(func=cmd_runs)

    explain = sub.add_parser(
        "explain",
        help="show why one application scored the way it did (local, no service)",
    )
    explain.add_argument("csv")
    explain.add_argument("--app-id", required=True, dest="app_id")
    explain.add_argument(
        "--map",
        action="append",
        default=[],
        metavar="TARGET=SOURCE",
        help="map a source header onto a schema field, e.g. --map app_id=\"CI Number\"",
    )
    explain.add_argument("--json", action="store_true", help="print the full breakdown as JSON")
    explain.set_defaults(func=cmd_explain)

    pending = sub.add_parser("pending", help="list applications awaiting review")
    pending.add_argument("run")
    pending.set_defaults(func=cmd_pending)

    review = sub.add_parser("review", help="approve or override one application")
    review.add_argument("run")
    review.add_argument("app_id")
    review.add_argument("--decision", required=True)
    review.add_argument("--reviewer", required=True)
    review.add_argument("--comment", default="")
    review.set_defaults(func=cmd_review)

    export = sub.add_parser("export", help="download the reviewed CSV")
    export.add_argument("run")
    export.add_argument("--out", default="reviewed_7rs.csv")
    export.add_argument("--include-pending", action="store_true")
    export.set_defaults(func=cmd_export)

    deps = sub.add_parser("deps", help="upload or show a run's dependency graph")
    deps.add_argument("run")
    deps.add_argument("--edges", help="dependency CSV to upload (omit to show current)")
    deps.set_defaults(func=cmd_deps)

    deps_export = sub.add_parser("deps-export", help="download the dependency report CSV")
    deps_export.add_argument("run")
    deps_export.add_argument("--out", default="dependency_report.csv")
    deps_export.set_defaults(func=cmd_deps_export)

    deps_map = sub.add_parser("deps-map", help="download the interactive dependency map HTML")
    deps_map.add_argument("run")
    deps_map.add_argument("--out", default="dependency_map.html")
    deps_map.set_defaults(func=cmd_deps_map)

    return parser


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
