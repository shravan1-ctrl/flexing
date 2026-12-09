"""Two-agent 7 Rs classification over an OpenAI-compatible API.

Agent 1 (classifier) proposes a pattern; agent 2 (verifier) reviews that
proposal against the same row and flags unsupported claims or missed
constraints. The hard zero-utilisation guardrail runs before either call.

This module is framework-free so it can be embedded in a CLI or called by the
HTTP service in ``r_service.py``.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Mapping

from classifier import (
    DISCOVERY_COLUMNS,
    LIVE_SYSTEM_PROMPT,
    SEVEN_RS,
    _clean,
    _extract_json,
    _is_guardrail,
    _normalise_r,
    classify_application,
)

VERIFIER_PROMPT = """You are a second-opinion enterprise cloud migration reviewer.
You receive ONE application inventory row and a proposed 7 Rs classification
from another agent. Check the proposal, do not re-classify from scratch.

Definitions:
- Rehost: move to cloud IaaS with little or no change.
- Replatform: targeted changes such as a managed database or managed containers.
- Refactor: re-architect for cloud-native capabilities.
- Repurchase: replace the custom build with a SaaS/commercial product.
- Retire: decommission and release the cost and risk.
- Retain: keep in place due to mainframe, edge, latency, regulatory or OT constraints.
- Relocate: move the runtime to a like-for-like platform with zero code changes.

Review rules:
1. Flag any claim in the reasoning that is not supported by the row.
2. Flag ignored hard constraints (mainframe, edge, <2ms latency, data residency,
   OT safety) and ignored stated intent (named SaaS, lift-and-shift, re-architecture).
3. Prefer the lowest-risk pattern that satisfies the stated business intent.
4. Never invent facts that are not in the row.

Return ONLY a JSON object:
{
  "agrees": true or false,
  "suggested_r": "one of Rehost, Replatform, Refactor, Repurchase, Retire, Retain, Relocate",
  "confidence": 0.0 to 1.0,
  "concerns": ["3 short, specific concerns, or an empty list"]
}
"""


@dataclass(frozen=True)
class AgentConfig:
    api_key: str
    model: str
    base_url: str | None = None
    verify: bool = True
    timeout: float = 60.0


def _client(config: AgentConfig):
    try:
        from openai import OpenAI
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError(
            "The 'openai' package is required. Run pip install -r requirements.txt."
        ) from exc
    return OpenAI(
        api_key=config.api_key,
        base_url=config.base_url or None,
        timeout=config.timeout,
        max_retries=1,
    )


def _chat_json(client: Any, model: str, system: str, user: str) -> dict[str, Any]:
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]
    try:
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=0.0,
            response_format={"type": "json_object"},
        )
    except Exception:
        # Some compatible gateways reject response_format; retry without it.
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=0.0,
        )
    content = response.choices[0].message.content or ""
    return _extract_json(content)


def _clamp_confidence(value: Any, default: float = 0.5) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if 1.0 < number <= 100.0:
        number = number / 100.0
    return round(min(1.0, max(0.0, number)), 2)


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"true", "yes", "agree", "agrees", "1"}


def _as_concerns(value: Any) -> list[str]:
    if isinstance(value, str):
        return [part.strip(" -•\t") for part in value.split("\n") if part.strip()][:4]
    if isinstance(value, (list, tuple)):
        return [str(item).strip() for item in value if str(item).strip()][:4]
    return []


def verify_application(
    row: Mapping[str, Any],
    proposal: Mapping[str, Any],
    config: AgentConfig,
) -> dict[str, Any]:
    """Ask the verifier agent to review the classifier's proposal."""

    payload = {column: _clean(row.get(column)) for column in DISCOVERY_COLUMNS}
    user = json.dumps(
        {
            "application": payload,
            "proposed_classification": {
                "primary_r": proposal.get("primary_r"),
                "confidence_score": proposal.get("confidence_score"),
                "reasoning": proposal.get("reasoning"),
                "migration_risks": proposal.get("migration_risks", []),
            },
        },
        indent=2,
        ensure_ascii=False,
    )

    data = _chat_json(_client(config), config.model, VERIFIER_PROMPT, user)
    suggested = _normalise_r(data.get("suggested_r")) or str(proposal.get("primary_r") or "")
    return {
        "agrees": _as_bool(data.get("agrees")),
        "suggested_r": suggested if suggested in SEVEN_RS else str(proposal.get("primary_r") or ""),
        "confidence": _clamp_confidence(data.get("confidence"), 0.5),
        "concerns": _as_concerns(data.get("concerns")),
    }


def classify_with_verifier(
    row: Mapping[str, Any],
    config: AgentConfig,
) -> dict[str, Any]:
    """Run guardrail, classifier agent and (optionally) the verifier agent.

    Returns ``classification`` (the validated result dict from classifier.py),
    ``verifier`` (None when skipped or failed) and ``error`` (non-empty when a
    live call failed and the deterministic result was used as a fallback).
    """

    if _is_guardrail(row):
        result = classify_application(row, mode="demo")
        return {
            "classification": result,
            "verifier": {
                "agrees": True,
                "suggested_r": "Retire",
                "confidence": 1.0,
                "concerns": [],
                "skipped": True,
            },
            "error": "",
        }

    try:
        result = classify_application(
            row,
            mode="live",
            api_key=config.api_key,
            model=config.model,
            base_url=config.base_url,
        )
    except Exception as exc:  # noqa: BLE001 - surfaced to the review queue
        fallback = classify_application(row, mode="demo")
        fallback["mode"] = "fallback"
        return {
            "classification": fallback,
            "verifier": None,
            "error": f"AI classification failed: {exc}",
        }

    if not config.verify:
        return {"classification": result, "verifier": None, "error": ""}

    try:
        verifier = verify_application(row, result, config)
    except Exception as exc:  # noqa: BLE001 - reviewed by a human instead
        return {
            "classification": result,
            "verifier": None,
            "error": f"Verifier agent failed: {exc}",
        }

    return {"classification": result, "verifier": verifier, "error": ""}
