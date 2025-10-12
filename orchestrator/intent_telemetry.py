"""Telemetry helpers for intent classification events."""
from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Dict, Optional


def _get_telemetry_path() -> Optional[Path]:
    path = os.getenv("AI_INTENT_TELEMETRY_PATH")
    if not path:
        return None
    try:
        return Path(path).expanduser()
    except Exception:
        return None


def log_intent_decision(
    *,
    prompt: str,
    intent: str,
    confidence: float,
    entities: Dict[str, Any],
    source: str,
    llm_latency_ms: Optional[int] = None,
    error: Optional[str] = None,
) -> None:
    """Persist a best-effort telemetry record if configured.

    Records are appended as JSON lines so downstream tooling can stream or batch
    process them without complex storage requirements.
    """

    telemetry_path = _get_telemetry_path()
    if telemetry_path is None:
        return

    payload = {
        "timestamp": datetime.now(tz=UTC).isoformat(),
        "intent": intent,
        "confidence": confidence,
        "entities": entities,
        "source": source,
        "prompt_excerpt": prompt[:200],
    }
    if llm_latency_ms is not None:
        payload["llm_latency_ms"] = llm_latency_ms
    if error is not None:
        payload["error"] = error

    try:
        telemetry_path.parent.mkdir(parents=True, exist_ok=True)
        with telemetry_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, ensure_ascii=False))
            handle.write("\n")
    except Exception:
        # Telemetry must never break the main flow
        return