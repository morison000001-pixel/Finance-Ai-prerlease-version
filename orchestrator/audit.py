"""Audit trail helpers for the prompt orchestrator."""
from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Dict, Optional
from uuid import uuid4

from .behaviour import BehaviourStore
from .event_stream import publish_audit_envelope, publish_guardrail_event


def _sanitize_envelope(envelope: Dict[str, Any]) -> Dict[str, Any]:
    sanitized = json.loads(json.dumps(envelope, ensure_ascii=False))
    artifacts = sanitized.get("artifacts", {})
    if "charts" in artifacts:
        artifacts["charts"] = [f"<chart-html length={len(str(item))}>" for item in artifacts["charts"]]
    logs = artifacts.get("logs", [])
    if logs:
        for entry in logs:
            for key in ("stdout", "stderr"):
                if key in entry and isinstance(entry[key], str):
                    entry[key] = entry[key][-2000:]
    sanitized["artifacts"] = artifacts
    return sanitized


def resolve_audit_log_path(*, base_dir: Path | None = None) -> Path:
    """Return the resolved path for the audit log, honoring env overrides."""

    env_path = os.getenv("AI_AUDIT_LOG_PATH")
    if env_path:
        return Path(env_path).expanduser()

    env_dir = os.getenv("AI_AUDIT_LOG_DIR")
    if env_dir:
        return Path(env_dir).expanduser() / "audit.log.jsonl"

    base = base_dir or Path(__file__).resolve().parent / "logs"
    return base / "audit.log.jsonl"


def resolve_guardrail_audit_log_path(*, base_dir: Path | None = None) -> Path:
    """Return the resolved path for guardrail audit events."""

    env_path = os.getenv("AI_GUARDRAIL_AUDIT_LOG_PATH")
    if env_path:
        return Path(env_path).expanduser()

    env_dir = os.getenv("AI_GUARDRAIL_AUDIT_LOG_DIR")
    if env_dir:
        return Path(env_dir).expanduser() / "guardrail-events.log.jsonl"

    base = base_dir or Path(__file__).resolve().parent / "logs"
    return base / "guardrail-events.log.jsonl"


def write_audit_entry(
    envelope: Dict[str, Any],
    *,
    base_dir: Path | None = None,
    publish: bool = True,
) -> Path:
    """Append a sanitized audit entry to the rolling JSONL log."""
    log_path = resolve_audit_log_path(base_dir=base_dir)
    log_path.parent.mkdir(parents=True, exist_ok=True)

    sanitized = _sanitize_envelope(envelope)
    sanitized["metadata"]["logged_at"] = datetime.now(tz=UTC).isoformat()

    payload = json.dumps(sanitized, ensure_ascii=False)

    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(payload + "\n")

    if publish:
        publish_audit_envelope(sanitized)

    store = BehaviourStore.from_env()
    if store is not None:
        try:
            store.update_from_envelope(sanitized)
        except Exception:
            # Behaviour analytics are best-effort; failures should not block audits.
            pass

    return log_path


def record_guardrail_event(
    *,
    conversation_id: str,
    event_type: str,
    event_timestamp: datetime,
    payload: Optional[Dict[str, Any]] = None,
    base_dir: Path | None = None,
    publish: bool = True,
) -> str:
    """Persist a guardrail audit event and optionally publish it."""

    if not conversation_id:
        raise ValueError("conversation_id is required")
    if not event_type:
        raise ValueError("event_type is required")

    timestamp_utc = event_timestamp.astimezone(UTC) if event_timestamp.tzinfo else event_timestamp.replace(tzinfo=UTC)
    event_id = str(uuid4())
    record = {
        "event_id": event_id,
        "conversation_id": conversation_id,
        "event_type": event_type,
        "event_timestamp": timestamp_utc.isoformat(),
        "payload": payload or {},
        "logged_at": datetime.now(tz=UTC).isoformat(),
    }

    log_path = resolve_guardrail_audit_log_path(base_dir=base_dir)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    if publish:
        publish_guardrail_event(record)

    store = BehaviourStore.from_env()
    if store is not None:
        try:
            store.record_guardrail_event(
                conversation_id=conversation_id,
                event_id=event_id,
                event_type=event_type,
                event_timestamp=record["event_timestamp"],
                payload=payload or {},
            )
        except Exception:
            pass

    return event_id
