"""7 Rs classification engine for the AI Cloud Migration Discovery tool.

Two engines are supported:

* ``demo`` - deterministic, explainable architectural rules that read like an
  AI architect's reasoning. Runs offline and needs no API key, so a shared
  demo URL always works for stakeholders.
* ``live`` - calls an OpenAI-compatible chat completion endpoint (OpenAI,
  Google Gemini's OpenAI-compatible endpoint, Azure OpenAI, OpenRouter, ...)
  and enforces a strict JSON contract.

A hard guardrail is applied before either engine runs:
``active_users_90d == 0`` and ``avg_cpu_pct <= 2`` => Retire at 99%.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Mapping, Sequence

# --------------------------------------------------------------------------- #
# Portfolio model
# --------------------------------------------------------------------------- #

SEVEN_RS: tuple[str, ...] = (
    "Rehost",
    "Replatform",
    "Refactor",
    "Repurchase",
    "Retire",
    "Retain",
    "Relocate",
)

#: Patterns that represent a move to cloud (Retain stays put, Retire leaves).
MIGRATION_RS: tuple[str, ...] = (
    "Rehost",
    "Replatform",
    "Refactor",
    "Repurchase",
    "Relocate",
)

R_META: dict[str, dict[str, str]] = {
    "Rehost": {
        "icon": "🖥️",
        "color": "#2563EB",
        "soft": "#DBEAFE",
        "title": "Rehost — Lift & Shift",
        "definition": "Move the workload to cloud infrastructure with little or no change.",
        "effort": "Low",
        "wave": "Wave 1 · Quick wins",
        "path": (
            "Move the servers to cloud IaaS as-is, right-size the instances after "
            "cutover, and retire the source data-centre footprint. Keep a separate "
            "modernisation track so technical debt is not frozen in place."
        ),
    },
    "Replatform": {
        "icon": "⚙️",
        "color": "#0891B2",
        "soft": "#CFFAFE",
        "title": "Replatform — Lift, Tinker & Shift",
        "definition": "Make targeted platform changes while moving to managed cloud services.",
        "effort": "Medium",
        "wave": "Wave 2 · Optimise",
        "path": (
            "Lift the application with targeted changes onto managed services "
            "(managed containers and/or a managed database) to cut licence and "
            "operations cost without undertaking a rewrite."
        ),
    },
    "Refactor": {
        "icon": "🧩",
        "color": "#7C3AED",
        "soft": "#EDE9FE",
        "title": "Refactor — Re-architect",
        "definition": "Redesign the application to exploit cloud-native capabilities.",
        "effort": "High",
        "wave": "Wave 3 · Re-architect",
        "path": (
            "Re-architect the monolith into independently deployable services with "
            "managed data, autoscaling and resilience patterns. Fund it as a product "
            "initiative with staged traffic cutover and a performance baseline."
        ),
    },
    "Repurchase": {
        "icon": "🛒",
        "color": "#DB2777",
        "soft": "#FCE7F3",
        "title": "Repurchase — Replace with SaaS",
        "definition": "Retire the custom build in favour of a commercial SaaS product.",
        "effort": "Medium",
        "wave": "Wave 2 · Rationalise",
        "path": (
            "Exit the custom build in favour of the SaaS replacement, then run a "
            "data-migration, integration-cutover and decommission plan so the two "
            "systems do not run indefinitely in parallel."
        ),
    },
    "Retire": {
        "icon": "🗑️",
        "color": "#64748B",
        "soft": "#E2E8F0",
        "title": "Retire — Decommission",
        "definition": "Switch the application off and release the cost and risk.",
        "effort": "Low",
        "wave": "Wave 1 · Decommission",
        "path": (
            "Archive records required by retention policy, remove upstream and "
            "downstream integrations, terminate licences and support contracts, "
            "then decommission the estate to release cost and risk."
        ),
    },
    "Retain": {
        "icon": "🔒",
        "color": "#D97706",
        "soft": "#FEF3C7",
        "title": "Retain — Keep in Place",
        "definition": "Keep the workload where it is for now; revisit at the next cycle.",
        "effort": "None",
        "wave": "Hold · Revisit",
        "path": (
            "Keep the workload in place for now, address end-of-support risk, and "
            "revisit at the next platform refresh or when a compliant cloud pattern "
            "(sovereign region, dedicated host, edge runtime) becomes viable."
        ),
    },
    "Relocate": {
        "icon": "📦",
        "color": "#059669",
        "soft": "#D1FAE5",
        "title": "Relocate — Move Without Change",
        "definition": "Move the runtime to a like-for-like cloud platform with zero code change.",
        "effort": "Low–Medium",
        "wave": "Wave 1 · Deadline-driven",
        "path": (
            "Relocate the workload without code changes to the equivalent cloud "
            "runtime (e.g. VMware Cloud on AWS or a managed Kubernetes service) to "
            "meet the facility deadline while preserving operational behaviour."
        ),
    },
}

DISCOVERY_COLUMNS: tuple[str, ...] = (
    "app_id",
    "app_name",
    "os",
    "tech_stack",
    "database",
    "hosting_env",
    "avg_cpu_pct",
    "active_users_90d",
    "compliance_notes",
    "business_context",
)

GUARDRAIL_CONFIDENCE = 0.99

_FIELD_COLUMNS = {
    "context": ("business_context",),
    "hosting": ("hosting_env",),
    "tech": ("tech_stack",),
    "os": ("os",),
    "db": ("database",),
    "compliance": ("compliance_notes",),
}

# --------------------------------------------------------------------------- #
# Rule book (Smart Demo Mode)
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class KeywordRule:
    """A single explainable signal that pushes weight towards one R."""

    r: str
    pattern: str
    weight: float
    note: str
    field: str = "all"


RULES: tuple[KeywordRule, ...] = (
    # ------------------------------------------------------------------ Retire
    KeywordRule(
        "Retire",
        r"\b(decommission(?:ed|ing)?|retire(?:d|ment)?|defunct|end[- ]of[- ](?:life|support)|obsolete|sunset(?:ted)?)\b",
        3.5,
        "the business has already approved decommissioning or has declared the platform end-of-life",
    ),
    KeywordRule(
        "Retire",
        r"\b(zero traffic|no traffic|zero users|no users|campaign ended|duplicate site|duplicate of|safe to (?:shut|turn off|delete))\b",
        3.5,
        "business context reports no remaining traffic and a duplicate or retired footprint",
    ),
    KeywordRule(
        "Retire",
        r"\b(replaced by|superseded by)\b",
        3.0,
        "a replacement system is already live in production",
    ),
    KeywordRule(
        "Retire",
        r"\b(flash|asp classic|ms access|windows server 2008|php 5\.6|mysql 5\.5|centos 7|windows server 2012)\b",
        1.0,
        "the runtime is end-of-support and not worth modernising",
    ),
    # -------------------------------------------------------------- Repurchase
    KeywordRule(
        "Repurchase",
        r"\b(saas|workday|servicenow|salesforce|successfactors|jira|zendesk|microsoft 365|office 365)\b",
        4.5,
        "a SaaS or commercial replacement is explicitly named in the business context",
    ),
    KeywordRule(
        "Repurchase",
        r"\b(replace(?:d)? with|replacement|switch to|move to (?:a )?(?:saas|commercial|vendor))\b",
        2.5,
        "the stated intent is to replace the custom build with a commercial product",
    ),
    KeywordRule(
        "Repurchase",
        r"\b(homegrown|in[- ]house|custom (?:hr|tool|app|built))\b",
        1.0,
        "the application is a low-differentiation homegrown tool",
    ),
    # ---------------------------------------------------------------- Relocate
    KeywordRule(
        "Relocate",
        r"\b(kubernetes|openshift|eks|aks|gke|container platform)\b",
        4.0,
        "the workload already runs on Kubernetes or a container platform",
        field="hosting",
    ),
    KeywordRule(
        "Relocate",
        r"\b(vmware cloud(?: on aws)?|vcf|azure vmware solution|avs)\b",
        4.5,
        "the target is a like-for-like VMware cloud landing zone",
    ),
    KeywordRule(
        "Relocate",
        r"\b(zero (?:code )?changes|without (?:any )?(?:code )?changes|no (?:code )?changes)\b",
        2.5,
        "the stated requirement is a move with zero code changes",
    ),
    KeywordRule(
        "Relocate",
        r"\b(eks|aks|gke)\b|\bkubernetes\b",
        3.0,
        "the business context names managed Kubernetes as the destination",
    ),
    KeywordRule(
        "Relocate",
        r"\b(data cent(?:er|re) lease|lease expires|colocation exit|exit deadline)\b",
        1.5,
        "a facility exit deadline forces a fast, low-change move",
    ),
    KeywordRule(
        "Relocate",
        r"\b(vmware|vsphere|hyper-v)\b",
        0.8,
        "the current virtualisation layer maps cleanly to cloud IaaS or VMware Cloud",
        field="hosting",
    ),
    # ------------------------------------------------------------------ Rehost
    KeywordRule(
        "Rehost",
        r"\b(lift[- ]and[- ]shift|lift & shift|rehost|re-host)\b",
        3.5,
        "the business has chosen a lift-and-shift approach",
    ),
    KeywordRule(
        "Rehost",
        r"\b(as[- ]is|without modification|no changes)\b",
        2.5,
        "the requirement is to move the application as-is",
    ),
    KeywordRule(
        "Rehost",
        r"\b(colocation|co-location|cloud vms?)\b",
        3.0,
        "a colocation exit deadline and cloud VM target make an IaaS move the fastest path",
    ),
    KeywordRule(
        "Rehost",
        r"\b(vmware|vsphere|hyper-v|physical)\b",
        1.0,
        "the server estate maps directly to cloud virtual machines",
        field="hosting",
    ),
    KeywordRule(
        "Rehost",
        r"\b(iis|c#|\.net|sql server 2016)\b",
        0.5,
        "the stack is fully supported on cloud IaaS",
    ),
    # -------------------------------------------------------------- Replatform
    KeywordRule(
        "Replatform",
        r"\bmanaged (?:cloud )?(?:db|database|postgres(?:ql)?|containers?|service|kubernetes|sql)\b",
        4.0,
        "the intent is to adopt managed database or container services",
    ),
    KeywordRule(
        "Replatform",
        r"\b(oracle|sql server|db2) licen[cs]e\b|\blicen[cs]e costs?\b|\bcut .*costs?\b|\breduce .*costs?\b",
        3.0,
        "licence cost reduction is an explicit driver",
    ),
    KeywordRule(
        "Replatform",
        r"\b(oracle|sql server)\b",
        1.0,
        "the proprietary database is a candidate for a managed or compatible service",
        field="db",
    ),
    KeywordRule(
        "Replatform",
        r"\b(moderni[sz]e|modern codebase|targeted upgrade)\b",
        1.5,
        "the target is a modest modernisation rather than a rewrite",
    ),
    KeywordRule(
        "Replatform",
        r"\b(java|spring boot|tomcat|\.net core|node)\b",
        0.5,
        "the stack has first-class managed-runtime options",
        field="tech",
    ),
    KeywordRule(
        "Replatform",
        r"\b(stable|minor changes?)\b",
        1.0,
        "the application is stable, so a low-drama platform swap is appropriate",
    ),
    KeywordRule(
        "Replatform",
        r"\bcontainer(?:s|ized|ised)?\b",
        1.5,
        "containerisation is part of the target architecture",
    ),
    # ----------------------------------------------------------------- Refactor
    KeywordRule(
        "Refactor",
        r"\b(microservices?|re[- ]?architect|rewrite)\b",
        5.0,
        "the business explicitly wants a microservices or re-architecture outcome",
    ),
    KeywordRule(
        "Refactor",
        r"\b(auto[- ]?scal(?:e|ing)|elastic(?:ity)?|scalability)\b",
        3.5,
        "autoscaling is a required non-functional outcome",
    ),
    KeywordRule(
        "Refactor",
        r"\b(crash(?:ing|es)?|bottleneck|performance|flash sales?|monolith)\b",
        2.5,
        "the current monolith shows capacity or availability pain under peak load",
    ),
    KeywordRule(
        "Refactor",
        r"\b(flagship|revenue)\b",
        2.0,
        "the application is a flagship revenue system where reliability has direct commercial impact",
    ),
    # ------------------------------------------------------------------- Retain
    KeywordRule(
        "Retain",
        r"\b(mainframe|z/os|as/400|ibm i)\b",
        6.0,
        "the workload is anchored to a mainframe platform with tightly coupled transaction semantics",
        field="hosting",
    ),
    KeywordRule(
        "Retain",
        r"\b(edge|iot gateway)\b",
        4.0,
        "the workload runs on edge hardware next to the industrial equipment",
        field="hosting",
    ),
    KeywordRule(
        "Retain",
        r"\b(mission[- ]critical|business[- ]critical|can(?:not|'t) (?:be )?(?:move|migrat))\b",
        2.5,
        "the business classifies the system as mission-critical",
    ),
    KeywordRule(
        "Retain",
        r"\b(regulatory|data residency|sovereignty|\bsox\b|hipaa)\b",
        2.0,
        "regulatory and data-residency constraints limit the available landing zones",
    ),
    KeywordRule(
        "Retain",
        r"\b(latency|real[- ]?time|<\s*2\s*ms|<2ms)\b",
        2.5,
        "the latency requirement is incompatible with a remote cloud region",
    ),
    KeywordRule(
        "Retain",
        r"\b(strict|lock[- ]?in|locked)\b",
        1.0,
        "the platform is described as strictly locked-in",
    ),
    KeywordRule(
        "Retain",
        r"\b(ot safety critical|safety critical)\b",
        4.0,
        "OT safety-critical controls require local deterministic execution",
        field="compliance",
    ),
    KeywordRule(
        "Retain",
        r"\bdata residency\b",
        3.0,
        "data-residency obligations anchor the workload to a specific jurisdiction",
        field="compliance",
    ),
    KeywordRule(
        "Retain",
        r"\bsox\b",
        1.0,
        "SOX change-management controls make a like-for-like move easier to evidence",
        field="compliance",
    ),
)

#: Used only to break ties for data with no strong signals at all.
PRIORS: dict[str, float] = {
    "Rehost": 0.35,
    "Replatform": 0.15,
    "Relocate": 0.10,
    "Refactor": 0.10,
    "Retain": 0.05,
    "Retire": 0.05,
    "Repurchase": 0.05,
}

#: Baseline migration risks per pattern, extended by row-specific conditions.
BASE_RISKS: dict[str, list[str]] = {
    "Rehost": [
        "Lift-and-shift preserves existing technical debt and makes later modernisation harder.",
        "Instances are often over-provisioned on day one; a right-sizing review is required after cutover.",
        "The move delivers little cloud-native benefit unless a follow-on modernisation track is funded.",
        "Network latency and egress patterns must be tested before the source data centre is switched off.",
    ],
    "Replatform": [
        "Database engine or version compatibility must be proven before the cutover window.",
        "Managed service quotas, limits and regional availability can force design changes.",
        "Application certification and regression testing are needed for the new platform version.",
        "A rollback path must exist until managed-service stability is demonstrated in production.",
    ],
    "Refactor": [
        "Re-architecture is the highest-cost, slowest path and needs product funding and dedicated engineering.",
        "Splitting a monolith introduces distributed-systems failure modes (retries, idempotency, observability).",
        "A staged strangler-pattern cutover and performance baseline are essential to avoid a big-bang release.",
        "Data decomposition and shared-database dependencies are usually the hardest part of the rewrite.",
    ],
    "Repurchase": [
        "Historical data migration and field mapping into the SaaS product are often underestimated.",
        "Integration cutover must be sequenced so the old and new systems do not run in parallel indefinitely.",
        "SaaS licensing, data-export rights and vendor lock-in need commercial review.",
        "User retraining and process change management drive adoption risk more than the technology.",
    ],
    "Retire": [
        "Hidden batch jobs, reports or downstream integrations may still depend on the application.",
        "Records retention policy may require archival or legal hold before shutdown.",
        "Licences and support contracts must be terminated explicitly to realise the savings.",
        "Users need a published migration path to the replacement system to avoid shadow IT.",
    ],
    "Retain": [
        "Remaining in place defers rather than removes the eventual migration decision.",
        "End-of-support platform components still need patching, vendor support and disaster recovery.",
        "Regulatory or latency constraints should be re-tested at every platform refresh cycle.",
        "Cost and skills exposure grow as the surrounding estate modernises.",
    ],
    "Relocate": [
        "The destination platform must be feature-compatible with the current runtime (versions, extensions, drivers).",
        "Network paths, latency and data-transfer costs between the new and remaining on-prem systems need validation.",
        "Kubernetes or VMware version skew can break operators, storage classes and ingress configuration.",
        "A zero-change move freezes the current architecture, so a separate modernisation roadmap is still required.",
    ],
}

RISK_CONDITIONS: tuple[tuple[str, str, str], ...] = (
    (
        "pci",
        "security",
        "PCI-DSS scope must be re-validated in the target landing zone, including segmentation, logging and key management.",
    ),
    (
        "sox",
        "governance",
        "SOX change-management and segregation-of-duties evidence must be reproduced in the cloud operating model.",
    ),
    (
        "data residency",
        "governance",
        "Data-residency obligations constrain the permitted cloud region and may require in-country services.",
    ),
    (
        "safety critical",
        "safety",
        "Safety-critical OT controls need deterministic local execution and an approved change-safety case.",
    ),
    (
        "end-of-support",
        "platform",
        "The operating system is out of vendor support, so it cannot be lifted to cloud without a patching or isolation decision.",
    ),
    (
        "oracle",
        "commercial",
        "Oracle licensing on cloud infrastructure requires a BYOL/ULA review before the target shape is committed.",
    ),
    (
        "mainframe",
        "platform",
        "Mainframe transaction semantics, batch windows and specialised skills have no direct cloud equivalent.",
    ),
    (
        "flash",
        "platform",
        "Flash/ASP Classic runtimes are unsupported on modern cloud images and block a straightforward move.",
    ),
)


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


def _clean(value: Any) -> str:
    """Return a stripped string, treating null-like values as empty."""

    if value is None:
        return ""
    text = str(value).strip()
    if text.lower() in {"nan", "none", "null", "na", "n/a"}:
        return ""
    return text


def _number(value: Any, default: float = 0.0) -> float:
    """Best-effort numeric conversion for CSV-sourced values."""

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if isinstance(value, float) and math.isnan(value):
            return default
        return float(value)
    text = _clean(value).replace("%", "").replace(",", "")
    if not text:
        return default
    try:
        return float(text)
    except ValueError:
        match = re.search(r"-?\d+(?:\.\d+)?", text)
        return float(match.group()) if match else default


def _has_number(row: Mapping[str, Any], column: str) -> bool:
    """True when a numeric column actually carries a value (not blank, None or n/a)."""

    return bool(re.search(r"\d", _clean(row.get(column, ""))))


def _text(row: Mapping[str, Any]) -> str:
    return " ".join(_clean(row.get(column, "")) for column in DISCOVERY_COLUMNS).lower()


def _field_text(row: Mapping[str, Any], field: str) -> str:
    columns = _FIELD_COLUMNS.get(field)
    if columns is None:
        return _text(row)
    return " ".join(_clean(row.get(column, "")) for column in columns).lower()


def _fmt_int(value: float) -> str:
    return f"{int(round(value)):,}"


def _fmt_pct(value: float) -> str:
    return f"{value:.0f}%" if float(value).is_integer() else f"{value:.1f}%"


def _is_guardrail(row: Mapping[str, Any]) -> bool:
    """Hard rule: zero users and effectively zero compute => Retire.

    Both values must be genuinely supplied. A blank cell is missing data, not
    evidence of zero utilisation, so it must never trigger decommissioning.
    """

    if not _has_number(row, "active_users_90d") or not _has_number(row, "avg_cpu_pct"):
        return False

    return _number(row.get("active_users_90d"), -1) == 0 and _number(
        row.get("avg_cpu_pct"), 101
    ) <= 2


# --------------------------------------------------------------------------- #
# Smart Demo Mode
# --------------------------------------------------------------------------- #


def _contributions(
    row: Mapping[str, Any],
) -> tuple[list[tuple[str, float, str]], list[str]]:
    """Return every scoring contribution as (R, weight, note), plus data gaps.

    This is the single source of truth for the demo engine: ``_score_row``
    aggregates it, and ``explain_row`` exposes it without duplicating rules.
    """

    users_known = _has_number(row, "active_users_90d")
    cpu_known = _has_number(row, "avg_cpu_pct")
    users = _number(row.get("active_users_90d"), 0.0) if users_known else 0.0
    cpu = _number(row.get("avg_cpu_pct"), 0.0) if cpu_known else 0.0
    items: list[tuple[str, float, str]] = []

    for rule in RULES:
        haystack = _text(row) if rule.field == "all" else _field_text(row, rule.field)
        if haystack and re.search(rule.pattern, haystack, re.IGNORECASE):
            items.append((rule.r, rule.weight, rule.note))

    # Numeric / utilisation signals ------------------------------------------------
    # Only score signals the inventory actually provides. Missing values are
    # recorded as gaps and are surfaced in the reasoning instead of being
    # silently treated as zero usage.
    if users_known:
        if users <= 0:
            items.append(("Retire", 6.0, "no active users were recorded in the last 90 days"))
            if cpu_known and cpu <= 2:
                items.append(("Retire", 1.5, "compute utilisation is effectively zero"))
        elif users <= 2:
            items.append(("Retire", 1.5, "only a token number of users remain active"))

    if cpu_known:
        if cpu >= 80:
            items.append(
                (
                    "Refactor",
                    2.5,
                    f"average CPU of {_fmt_pct(cpu)} shows the current footprint is capacity-constrained",
                )
            )
        elif cpu >= 60:
            items.append(
                (
                    "Refactor",
                    1.0,
                    f"elevated average CPU of {_fmt_pct(cpu)} signals capacity pressure",
                )
            )
        elif cpu < 40:
            items.append(("Rehost", 0.5, "utilisation is low enough to right-size on arrival"))

    if users_known and users >= 10_000:
        items.append(
            (
                "Refactor",
                1.5,
                f"a user base of {_fmt_int(users)} amplifies the benefit of elastic scaling",
            )
        )

    # Compliance-driven signals ----------------------------------------------------
    compliance = _clean(row.get("compliance_notes", "")).lower()
    if "pci" in compliance and "residency" in compliance:
        items.append(
            (
                "Retain",
                1.0,
                "combined PCI-DSS and residency obligations narrow the landing-zone options",
            )
        )

    missing: list[str] = []
    if not users_known:
        missing.append("active_users_90d")
    if not cpu_known:
        missing.append("avg_cpu_pct")

    return items, missing


def _score_row(
    row: Mapping[str, Any],
) -> tuple[dict[str, float], dict[str, list[str]], list[str]]:
    """Apply the deterministic rule book and return scores, evidence and gaps."""

    items, missing = _contributions(row)
    scores = dict(PRIORS)
    evidence: dict[str, list[str]] = {r: [] for r in SEVEN_RS}

    for r, weight, note in items:
        scores[r] += weight
        if note not in evidence[r]:
            evidence[r].append(note)

    return scores, evidence, missing


def _confidence(winner_score: float, margin: float) -> float:
    """Map rule strength + separation into a realistic confidence score."""

    raw = (
        0.62
        + 0.05 * min(winner_score, 3.0)
        + 0.035 * min(margin, 4.0)
        + 0.02 * math.log1p(max(winner_score, 0.0))
    )
    return round(min(0.97, max(0.58, raw)), 2)


def explain_row(row: Mapping[str, Any]) -> dict[str, Any]:
    """Explain one demo-mode decision without calling any model.

    Returns the winner, the full score table, every weighted contribution and
    the confidence arithmetic behind it. The guardrail short-circuits scoring,
    exactly as it does in :func:`_demo_classify`.
    """

    app_id = _clean(row.get("app_id"))
    app_name = _clean(row.get("app_name"))

    if _is_guardrail(row):
        note = "0 active users and <=2% CPU triggered the hard decommission guardrail"
        return {
            "app_id": app_id,
            "app_name": app_name,
            "guardrail": True,
            "winner": "Retire",
            "confidence_score": GUARDRAIL_CONFIDENCE,
            "runner_up": None,
            "margin": None,
            "missing": [],
            "scores": {},
            "priors": dict(PRIORS),
            "contributions": {},
            "evidence": [note],
            "reasoning": _build_reasoning(row, "Retire", [note], True, []),
            "migration_risks": _build_risks(row, "Retire", True),
        }

    items, missing = _contributions(row)
    scores = dict(PRIORS)
    for r, weight, _ in items:
        scores[r] += weight

    ranked = sorted(SEVEN_RS, key=lambda r: (scores[r], PRIORS[r]), reverse=True)
    winner, runner_up = ranked[0], ranked[1]
    margin = round(scores[winner] - scores[runner_up], 2)
    confidence = _confidence(scores[winner], margin)
    if missing:
        confidence = min(confidence, 0.70)

    contributions: dict[str, list[dict[str, Any]]] = {r: [] for r in SEVEN_RS}
    for r, weight, note in items:
        contributions[r].append({"weight": round(weight, 2), "note": note})

    notes = [entry["note"] for entry in contributions[winner]]
    return {
        "app_id": app_id,
        "app_name": app_name,
        "guardrail": False,
        "winner": winner,
        "confidence_score": confidence,
        "runner_up": runner_up,
        "margin": margin,
        "missing": missing,
        "scores": {r: round(scores[r], 2) for r in ranked},
        "priors": dict(PRIORS),
        "contributions": contributions,
        "evidence": notes,
        "reasoning": _build_reasoning(row, winner, notes, False, missing),
        "migration_risks": _build_risks(row, winner, False),
    }


def _usage_caveat(missing: Sequence[str]) -> str:
    if not missing:
        return ""
    fields = " and ".join(missing)
    verb = "was" if len(missing) == 1 else "were"
    return (
        f" Note: {fields} {verb} not supplied for this application, so this decision "
        "rests on architecture and business context only and should be validated "
        "against monitoring data before funding."
    )


def _build_reasoning(
    row: Mapping[str, Any],
    winner: str,
    notes: Sequence[str],
    guardrail: bool,
    missing: Sequence[str] = (),
) -> str:
    name = _clean(row.get("app_name")) or "This application"
    os_name = _clean(row.get("os")) or "an unknown OS"
    tech = _clean(row.get("tech_stack")) or "an undocumented stack"
    database = _clean(row.get("database")) or "an undocumented database"
    hosting = _clean(row.get("hosting_env")) or "an unknown hosting environment"
    users = _number(row.get("active_users_90d"), 0)
    cpu = _number(row.get("avg_cpu_pct"), 0)
    compliance = _clean(row.get("compliance_notes"))
    meta = R_META[winner]

    facts = (
        f"{name} runs {tech} on {os_name} with {database} on {hosting}, serving "
        f"{_fmt_int(users)} active users at {_fmt_pct(cpu)} average CPU."
    )

    if guardrail:
        return (
            f"Hard guardrail triggered: {name} records 0 active users over the last 90 days "
            f"and {_fmt_pct(cpu)} average CPU, which meets the zero-utilisation decommission "
            "threshold. No business workload is consuming the application, so it is classified "
            f"{winner} with 99% confidence. Archive any records required by retention policy, "
            "confirm no batch or integration consumers remain, then decommission."
        )

    because = "; ".join(notes[:3]) if notes else "the available inventory signals point to a low-change move"
    reasoning = (
        f"{facts} The {winner} pattern scores highest because {because}. "
        f"{meta['path']}"
    )
    if compliance:
        reasoning += (
            f" Compliance scope ({compliance}) must be carried into the target landing zone "
            "and re-validated during cutover."
        )
    if missing:
        reasoning += _usage_caveat(missing)
    return reasoning


def _build_risks(row: Mapping[str, Any], winner: str, guardrail: bool) -> list[str]:
    if guardrail:
        return [
            "Hidden batch jobs, reports or downstream integrations may still depend on the application.",
            "Records retention or legal-hold policy may require archival before shutdown.",
            "Licences and support contracts must be terminated explicitly to realise the savings.",
            "Users need a published route to the replacement system to avoid shadow IT.",
        ]

    risks = list(BASE_RISKS[winner])
    haystack = _text(row)
    if "pci" in haystack:
        risks.append(RISK_CONDITIONS[0][2])
    if "sox" in haystack:
        risks.append(RISK_CONDITIONS[1][2])
    if "data residency" in haystack:
        risks.append(RISK_CONDITIONS[2][2])
    if "safety critical" in haystack:
        risks.append(RISK_CONDITIONS[3][2])
    if re.search(r"windows server (?:2008|2012)|centos 7|php 5\.6|mysql 5\.5", haystack):
        risks.append(RISK_CONDITIONS[4][2])
    if "oracle" in haystack:
        risks.append(RISK_CONDITIONS[5][2])
    if "mainframe" in haystack or "z/os" in haystack:
        risks.append(RISK_CONDITIONS[6][2])
    if "flash" in haystack:
        risks.append(RISK_CONDITIONS[7][2])

    # De-duplicate while preserving order, and keep the card readable.
    deduped: list[str] = []
    for risk in risks:
        if risk not in deduped:
            deduped.append(risk)
    return deduped[:6]


def _demo_classify(row: Mapping[str, Any]) -> dict[str, Any]:
    guardrail = _is_guardrail(row)
    missing: list[str] = []
    if guardrail:
        winner = "Retire"
        confidence = GUARDRAIL_CONFIDENCE
        notes = ["0 active users and <=2% CPU triggered the hard decommission guardrail"]
        scores = {r: 0.0 for r in SEVEN_RS}
        scores["Retire"] = 99.0
        alternatives: list[dict[str, Any]] = []
    else:
        scores, evidence, missing = _score_row(row)
        ranked = sorted(SEVEN_RS, key=lambda r: (scores[r], PRIORS[r]), reverse=True)
        winner = ranked[0]
        runner_up = ranked[1]
        margin = scores[winner] - scores[runner_up]
        confidence = _confidence(scores[winner], margin)
        if missing:
            # Do not claim high confidence when the portfolio record is incomplete.
            confidence = min(confidence, 0.70)
        notes = evidence[winner]
        alternatives = [
            {"primary_r": r, "score": round(scores[r], 2)} for r in ranked[1:3] if scores[r] > 0.4
        ]

    return {
        "app_id": _clean(row.get("app_id")),
        "app_name": _clean(row.get("app_name")),
        "primary_r": winner,
        "confidence_score": confidence,
        "reasoning": _build_reasoning(row, winner, notes, guardrail, missing),
        "migration_risks": _build_risks(row, winner, guardrail),
        "mode": "guardrail" if guardrail else "demo",
        "guardrail_applied": guardrail,
        "evidence": list(notes),
        "alternatives": alternatives,
        "effort": R_META[winner]["effort"],
        "wave": R_META[winner]["wave"],
        "classified_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


# --------------------------------------------------------------------------- #
# Live Online AI (OpenAI / Gemini-compatible)
# --------------------------------------------------------------------------- #

LIVE_SYSTEM_PROMPT = """You are a senior enterprise cloud migration architect.
Classify exactly ONE application into exactly ONE of the 7 Rs.

Definitions:
- Rehost: lift and shift to cloud IaaS with little or no change.
- Replatform: targeted changes, e.g. move to a managed database or managed containers.
- Refactor: re-architect the application to use cloud-native capabilities.
- Repurchase: replace the custom build with a SaaS or commercial product.
- Retire: decommission the application and release the cost and risk.
- Retain: keep the workload in place for now due to mission-critical, regulatory, latency or OT constraints.
- Relocate: move the runtime to a like-for-like cloud platform (VMware Cloud, managed Kubernetes) with zero code changes.

Rules:
1. Never invent facts that are not present in the input.
2. If active_users_90d == 0 and avg_cpu_pct <= 2, you MUST return Retire with confidence_score 0.99.
3. Prefer the lowest-risk pattern that satisfies the stated business intent.
4. reasoning must be 2-4 sentences and cite concrete facts from the input.

Return ONLY a JSON object with exactly these keys:
{
  "primary_r": "one of Rehost, Replatform, Refactor, Repurchase, Retire, Retain, Relocate",
  "confidence_score": 0.0 to 1.0,
  "reasoning": "2-4 sentences citing the application facts",
  "migration_risks": ["3 to 6 short, specific risk statements"]
}"""


def _extract_json(text: str) -> dict[str, Any]:
    """Parse a JSON object out of a model response, tolerating code fences."""

    if not text or not text.strip():
        raise ValueError("The AI model returned an empty response.")
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start == -1 or end <= start:
            raise ValueError("The AI response did not contain a JSON object.") from None
        data = json.loads(cleaned[start : end + 1])
    if not isinstance(data, dict):
        raise ValueError("The AI response JSON was not an object.")
    return data


def _normalise_r(value: Any) -> str | None:
    text = re.sub(r"[^a-z]", "", str(value or "").lower())
    aliases = {
        "rehost": "Rehost",
        "rehosting": "Rehost",
        "liftshift": "Rehost",
        "replatform": "Replatform",
        "replatforming": "Replatform",
        "liftinker": "Replatform",
        "refactor": "Refactor",
        "refactoring": "Refactor",
        "rearchitect": "Refactor",
        "repurchase": "Repurchase",
        "replace": "Repurchase",
        "saas": "Repurchase",
        "retire": "Retire",
        "retirement": "Retire",
        "decommission": "Retire",
        "retain": "Retain",
        "rehostretain": "Retain",
        "relocate": "Relocate",
        "relocation": "Relocate",
    }
    if text in aliases:
        return aliases[text]
    for key, r in aliases.items():
        if key and key in text:
            return r
    return None


def _normalise_live_payload(payload: Mapping[str, Any], row: Mapping[str, Any]) -> dict[str, Any]:
    primary = _normalise_r(payload.get("primary_r"))
    if primary is None:
        raise ValueError(
            f"The AI returned an invalid primary_r: {payload.get('primary_r')!r}. "
            f"Expected one of {', '.join(SEVEN_RS)}."
        )

    confidence = _number(payload.get("confidence_score"), 0.0)
    if 1.0 < confidence <= 100.0:
        confidence = confidence / 100.0
    confidence = round(min(1.0, max(0.0, confidence)), 2)

    reasoning = payload.get("reasoning")
    if not isinstance(reasoning, str) or not reasoning.strip():
        raise ValueError("The AI response is missing a reasoning string.")

    raw_risks = payload.get("migration_risks")
    if isinstance(raw_risks, str):
        risks = [part.strip(" -•\t") for part in re.split(r"[\n;]+", raw_risks) if part.strip()]
    elif isinstance(raw_risks, (list, tuple)):
        risks = [str(item).strip() for item in raw_risks if str(item).strip()]
    else:
        risks = []
    if not risks:
        risks = _build_risks(row, primary, guardrail=False)

    guardrail = _is_guardrail(row)
    if guardrail:
        primary = "Retire"
        confidence = GUARDRAIL_CONFIDENCE

    missing = [
        column
        for column in ("active_users_90d", "avg_cpu_pct")
        if not _has_number(row, column)
    ]
    if missing and not guardrail:
        confidence = min(confidence, 0.70)
        reasoning = reasoning.strip() + _usage_caveat(missing)

    return {
        "app_id": _clean(row.get("app_id")),
        "app_name": _clean(row.get("app_name")),
        "primary_r": primary,
        "confidence_score": confidence,
        "reasoning": reasoning.strip(),
        "migration_risks": risks[:6],
        "mode": "guardrail" if guardrail else "live",
        "guardrail_applied": guardrail,
        "evidence": [],
        "alternatives": [],
        "effort": R_META[primary]["effort"],
        "wave": R_META[primary]["wave"],
        "classified_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def _call_live_model(
    row: Mapping[str, Any],
    api_key: str,
    model: str,
    base_url: str | None,
) -> str:
    try:
        from openai import OpenAI
    except ImportError as exc:  # pragma: no cover - dependency error path
        raise RuntimeError("The 'openai' package is not installed. Run pip install -r requirements.txt.") from exc

    client = OpenAI(api_key=api_key, base_url=base_url or None, timeout=60.0, max_retries=1)
    payload = {column: _clean(row.get(column)) for column in DISCOVERY_COLUMNS}
    user_message = (
        "Classify this application inventory record:\n"
        + json.dumps(payload, indent=2, ensure_ascii=False)
    )
    messages = [
        {"role": "system", "content": LIVE_SYSTEM_PROMPT},
        {"role": "user", "content": user_message},
    ]
    try:
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=0.1,
            response_format={"type": "json_object"},
        )
    except Exception:
        # Some OpenAI-compatible gateways (and some Gemini models) reject
        # response_format; retry once without it and rely on prompt discipline.
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=0.1,
        )
    return response.choices[0].message.content or ""


def _live_classify(
    row: Mapping[str, Any],
    api_key: str,
    model: str,
    base_url: str | None,
) -> dict[str, Any]:
    if not api_key:
        raise ValueError("An API key is required for Live AI mode.")
    if not model:
        raise ValueError("A model name is required for Live AI mode.")
    content = _call_live_model(row, api_key, model, base_url)
    return _normalise_live_payload(_extract_json(content), row)


def validate_credentials(api_key: str, base_url: str | None = None, model: str | None = None) -> tuple[bool, str]:
    """Lightweight credential check used by the sidebar 'Test connection' button."""

    if not api_key:
        return False, "Enter an API key first."
    try:
        from openai import OpenAI

        client = OpenAI(api_key=api_key, base_url=base_url or None, timeout=20.0, max_retries=0)
        client.models.list()
        return True, "Connection successful - the API key is valid."
    except Exception as exc:  # noqa: BLE001 - surfaced directly to the operator
        return False, f"Connection failed: {exc}"


# --------------------------------------------------------------------------- #
# Public API
# --------------------------------------------------------------------------- #


def classify_application(
    row: Mapping[str, Any],
    mode: str = "demo",
    api_key: str | None = None,
    model: str | None = None,
    base_url: str | None = None,
) -> dict[str, Any]:
    """Classify one discovery row into a 7 Rs pattern.

    Parameters
    ----------
    row:
        Mapping with the discovery columns.
    mode:
        ``"demo"`` for the deterministic offline engine or ``"live"`` for an
        OpenAI/Gemini-compatible API call. The decommission guardrail applies
        in both modes.
    """

    normalised_mode = (mode or "demo").strip().lower()
    if normalised_mode in {"demo", "smart", "smart demo", "rules"}:
        return _demo_classify(row)
    if normalised_mode in {"live", "ai", "online"}:
        if _is_guardrail(row):
            # Guardrail wins even if the network or key is unavailable.
            return _demo_classify(row)
        return _live_classify(
            row,
            api_key=api_key or "",
            model=model or "",
            base_url=base_url or None,
        )
    raise ValueError(f"Unknown classification mode: {mode!r}")


def classify_portfolio(rows: Sequence[Mapping[str, Any]], **kwargs: Any) -> list[dict[str, Any]]:
    """Convenience wrapper for small portfolios."""

    return [classify_application(row, **kwargs) for row in rows]


__all__ = [
    "SEVEN_RS",
    "MIGRATION_RS",
    "R_META",
    "DISCOVERY_COLUMNS",
    "GUARDRAIL_CONFIDENCE",
    "classify_application",
    "classify_portfolio",
    "explain_row",
    "validate_credentials",
]
