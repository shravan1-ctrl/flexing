"""Discovery CSV/Schema adapter shared by the R service and its CLI client.

Accepts common inventory headers and maps them onto the canonical 10-column
discovery schema used by ``classifier.py``. Missing numeric values are kept as
``None`` (unknown), never silently converted to zero.
"""

from __future__ import annotations

import re
from typing import Any, Mapping

import pandas as pd

from classifier import DISCOVERY_COLUMNS

REQUIRED_COLUMNS: tuple[str, ...] = (
    "app_id",
    "app_name",
    "avg_cpu_pct",
    "active_users_90d",
)

ALIASES: dict[str, set[str]] = {
    "app_id": {
        "app_id",
        "appid",
        "application_id",
        "applicationid",
        "id",
        "ci_id",
        "ci",
        "asset_id",
        "service_id",
        "sys_id",
    },
    "app_name": {
        "app_name",
        "appname",
        "application_name",
        "application",
        "name",
        "ci_name",
        "service_name",
        "title",
    },
    "os": {
        "os",
        "os_name",
        "operating_system",
        "operating_system_name",
        "platform",
    },
    "tech_stack": {
        "tech_stack",
        "technology",
        "technology_stack",
        "tech",
        "stack",
        "runtime",
        "framework",
        "languages",
        "programming_language",
    },
    "database": {
        "database",
        "db",
        "db_engine",
        "database_engine",
        "database_type",
        "rdbms",
    },
    "hosting_env": {
        "hosting_env",
        "hosting",
        "hosting_environment",
        "environment",
        "host_type",
        "infrastructure",
        "deployment",
        "platform_type",
        "location",
    },
    "avg_cpu_pct": {
        "avg_cpu_pct",
        "avg_cpu",
        "average_cpu",
        "cpu",
        "cpu_pct",
        "cpu_percent",
        "cpu_utilization",
        "cpu_utilization_pct",
        "avg_cpu_utilization",
    },
    "active_users_90d": {
        "active_users_90d",
        "active_users",
        "users_90d",
        "user_count",
        "users",
        "mau",
        "monthly_active_users",
        "active_user_count",
        "logins_90d",
    },
    "compliance_notes": {
        "compliance_notes",
        "compliance",
        "compliance_scope",
        "regulatory",
        "data_classification",
    },
    "business_context": {
        "business_context",
        "business_notes",
        "context",
        "notes",
        "description",
        "comments",
        "purpose",
        "business_purpose",
    },
}


def _norm(value: object) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(value).strip().lower()).strip("_")


def _clean(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and pd.isna(value):
        return ""
    text = str(value).strip()
    return "" if text.lower() in {"nan", "none", "null", "n/a", "na"} else text


def map_frame(
    raw: pd.DataFrame,
    overrides: Mapping[str, str] | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Return a canonical 10-column frame plus a mapping report.

    ``overrides`` maps a canonical target to the source header, e.g.
    ``{"app_id": "CI Number"}``, for inventories with unusual headers.
    """

    frame = raw.copy()
    frame.columns = [_norm(column) for column in frame.columns]
    by_norm: dict[str, str] = {}
    for column in frame.columns:
        by_norm.setdefault(column, column)

    rename: dict[str, str] = {}
    matched: dict[str, str] = {}

    for target, source in (overrides or {}).items():
        key = _norm(source)
        if key in by_norm and target in DISCOVERY_COLUMNS and key not in rename.values():
            rename[by_norm[key]] = target
            matched[target] = key

    for column in frame.columns:
        if column in rename:
            continue
        for target, aliases in ALIASES.items():
            if column == target or column in aliases:
                if target not in matched:
                    rename[column] = target
                    matched[target] = column
                break

    mapped = frame.rename(columns=rename)
    mapped = mapped.loc[:, ~mapped.columns.duplicated()]

    missing = [column for column in REQUIRED_COLUMNS if column not in mapped.columns]
    if missing:
        raise ValueError(
            "Missing required column(s): "
            + ", ".join(missing)
            + ". Required: app_id, app_name, avg_cpu_pct, active_users_90d. "
            "Rename the source headers or supply --map target=source."
        )

    for column in DISCOVERY_COLUMNS:
        if column not in mapped.columns:
            mapped[column] = ""
    mapped = mapped.loc[:, list(DISCOVERY_COLUMNS)]

    for column in DISCOVERY_COLUMNS:
        if column in {"avg_cpu_pct", "active_users_90d"}:
            continue
        mapped[column] = mapped[column].map(_clean)

    cpu_text = mapped["avg_cpu_pct"].map(_clean).str.replace("%", "", regex=False).str.replace(",", "", regex=False)
    users_text = mapped["active_users_90d"].map(_clean).str.replace(",", "", regex=False)
    mapped["avg_cpu_pct"] = pd.to_numeric(cpu_text, errors="coerce").clip(0, 100)
    mapped["active_users_90d"] = pd.to_numeric(users_text, errors="coerce").clip(lower=0).round()

    keep = ~(
        (mapped["app_name"] == "")
        & (mapped["tech_stack"] == "")
        & (mapped["hosting_env"] == "")
    )
    mapped = mapped.loc[keep].reset_index(drop=True)
    if mapped.empty:
        raise ValueError("The file contains no application rows.")

    seen: dict[str, int] = {}
    ids: list[str] = []
    for index, value in enumerate(mapped["app_id"]):
        app_id = value or f"APP-{index + 1:03d}"
        if app_id in seen:
            seen[app_id] += 1
            app_id = f"{app_id}-{seen[app_id]}"
        else:
            seen[app_id] = 1
        ids.append(app_id)
    mapped["app_id"] = ids
    mapped["app_name"] = mapped["app_name"].replace("", "Unnamed application")

    report = {
        "rows": len(mapped),
        "matched_columns": matched,
        "added_columns": [
            column
            for column in DISCOVERY_COLUMNS
            if column not in matched and column not in {"avg_cpu_pct", "active_users_90d"}
        ],
    }
    return mapped, report


def frame_to_records(frame: pd.DataFrame) -> list[dict[str, Any]]:
    """Convert a canonical frame to JSON-safe records (NaN becomes None)."""

    records: list[dict[str, Any]] = []
    for row in frame.to_dict(orient="records"):
        record: dict[str, Any] = {}
        for column in DISCOVERY_COLUMNS:
            value = row.get(column)
            if isinstance(value, float) and pd.isna(value):
                record[column] = None
            else:
                record[column] = value
        records.append(record)
    return records
