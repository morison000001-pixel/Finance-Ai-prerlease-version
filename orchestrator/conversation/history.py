"""Helpers for retrieving recent conversational envelopes from the audit log."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..audit import resolve_audit_log_path


def _extract_history_entry(payload: Dict[str, Any]) -> Dict[str, Any]:
    metadata: Dict[str, Any] = payload.get("metadata", {})
    intent: Dict[str, Any] = payload.get("intent", {})
    artifacts: Dict[str, Any] = payload.get("artifacts", {})

    sentiment_meta: Optional[Dict[str, Any]] = metadata.get("sentiment")
    psychology_artifacts: Dict[str, Any] = artifacts.get("psychology", {}) or {}
    score_card: Optional[Dict[str, Any]] = psychology_artifacts.get("score_card")

    entry: Dict[str, Any] = {
        "request_id": metadata.get("request_id"),
        "logged_at": metadata.get("logged_at"),
        "prompt": metadata.get("prompt"),
        "intent_name": intent.get("name"),
        "intent_confidence": intent.get("confidence"),
        "entities": intent.get("entities") or {},
        "clarifications": intent.get("clarifications") or [],
        "execution_status": (payload.get("execution") or {}).get("status"),
        "sentiment_score": (sentiment_meta or {}).get("score"),
        "sentiment_label": (sentiment_meta or {}).get("label"),
        "psychology_score": (score_card or {}).get("score"),
        "psychology_level": (score_card or {}).get("level"),
        "market_pulse": metadata.get("market_pulse"),
        "warnings": payload.get("warnings") or [],
        "errors": payload.get("errors") or [],
    }

    behaviour_artifacts: Dict[str, Any] = artifacts.get("behaviour", {}) or {}
    insights: Optional[Dict[str, Any]] = behaviour_artifacts.get("insights")
    if insights:
        metrics = insights.get("metrics") or {}
        entry["behaviour_execution_rate"] = metrics.get("execution_rate")
        entry["behaviour_failure_rate"] = metrics.get("failure_rate")

    return entry


def fetch_conversation_history(
    user_id: str,
    *,
    limit: int = 10,
    base_dir: Path | None = None,
) -> List[Dict[str, Any]]:
    """Fetch recent conversation envelopes for a user from the audit trail."""

    if limit <= 0:
        return []

    log_path = resolve_audit_log_path(base_dir=base_dir)
    if not log_path.exists():
        return []

    try:
        lines = log_path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []

    history: List[Dict[str, Any]] = []
    for raw in reversed(lines):
        if len(history) >= limit:
            break
        if not raw.strip():
            continue
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            continue
        metadata = payload.get("metadata", {})
        if metadata.get("user_id") != user_id:
            continue
        history.append(_extract_history_entry(payload))

    return history