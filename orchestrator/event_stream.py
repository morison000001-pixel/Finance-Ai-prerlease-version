"""Lightweight Redis Stream publisher used by audit and chat services.

Connections are established lazily and only if the required environment
variables are present. When Redis or the connection details are missing the
publish helpers simply no-op, keeping the system resource friendly.
"""
from __future__ import annotations

import json
import os
from functools import lru_cache
from typing import Any, Dict, Optional

try:  # Optional dependency; callers degrade gracefully.
    import redis
except Exception:  # pragma: no cover - import guard for environments without redis
    redis = None  # type: ignore


DEFAULT_STREAM_NAME = "finance_ai_events"


def _stream_name() -> str:
    return os.getenv("AI_EVENT_STREAM", DEFAULT_STREAM_NAME)


def _redis_url() -> Optional[str]:
    return os.getenv("AI_EVENT_STREAM_URL")


@lru_cache(maxsize=1)
def _get_client() -> Optional["redis.Redis"]:
    url = _redis_url()
    if not url or redis is None:
        return None
    try:
        return redis.from_url(url, decode_responses=True, health_check_interval=30)
    except Exception:
        return None


def publish_event(event: Dict[str, Any], *, stream: Optional[str] = None) -> bool:
    """Publish an event payload onto the configured Redis Stream.

    Returns True when the event is accepted by Redis, False otherwise. Redis is
    treated as an optional component—lack of configuration or dependency is not
    considered an error path.
    """

    client = _get_client()
    if client is None:
        return False

    stream_name = stream or _stream_name()
    try:
        client.xadd(
            stream_name,
            {"payload": json.dumps(event, ensure_ascii=False)},
            maxlen=2000,
            approximate=True,
        )
    except Exception:
        return False
    return True


def publish_audit_envelope(envelope: Dict[str, Any]) -> bool:
    """Publish a sanitized audit envelope to the default stream."""

    event = {
        "type": "audit.envelope",
        "version": "1.0",
        "payload": envelope,
    }
    return publish_event(event)


def publish_guardrail_event(event_payload: Dict[str, Any]) -> bool:
    """Publish a guardrail audit event to the default stream."""

    event = {
        "type": "audit.guardrail_event",
        "version": "1.0",
        "payload": event_payload,
    }
    return publish_event(event)