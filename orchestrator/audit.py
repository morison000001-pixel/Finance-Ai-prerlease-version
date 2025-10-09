"""Audit trail helpers for the prompt orchestrator."""
from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Dict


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


def write_audit_entry(
    envelope: Dict[str, Any],
    *,
    base_dir: Path | None = None,
) -> Path:
    """Append a sanitized audit entry to the rolling JSONL log."""
    base_dir = base_dir or Path(__file__).resolve().parent
    log_dir = base_dir / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / "audit.log.jsonl"

    sanitized = _sanitize_envelope(envelope)
    sanitized["metadata"]["logged_at"] = datetime.now(tz=UTC).isoformat()

    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(sanitized, ensure_ascii=False) + "\n")

    return log_path
