"""Convenience wrappers around the pluggable orchestrator event bus."""
from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

from .event_bus import (
    StreamEvent,
    acknowledge_default_event,
    ensure_default_consumer_group,
    get_event_bus_adapter,
    poll_default_consumer_group,
    poll_default_stream,
    publish_to_default_stream,
)


DEFAULT_STREAM_NAME = "finance_ai_events"


def _stream_name() -> str:
    return os.getenv("AI_EVENT_STREAM", DEFAULT_STREAM_NAME)


def publish_event(event: Dict[str, Any], *, stream: Optional[str] = None) -> bool:
    """Publish an event payload onto the configured event stream."""

    stream_name = stream or _stream_name()
    adapter = get_event_bus_adapter()
    return adapter.publish(stream_name, event)


def publish_audit_envelope(envelope: Dict[str, Any]) -> bool:
    """Publish a sanitized audit envelope to the default stream."""

    event = {
        "type": "audit.envelope",
        "version": "1.0",
        "payload": envelope,
    }
    return publish_to_default_stream(event)


def publish_guardrail_event(event_payload: Dict[str, Any]) -> bool:
    """Publish a guardrail audit event to the default stream."""

    event = {
        "type": "audit.guardrail_event",
        "version": "1.0",
        "payload": event_payload,
    }
    return publish_to_default_stream(event)


def poll_events(
    *,
    last_id: str = "0-0",
    block_ms: int = 1000,
    count: int = 10,
) -> List[StreamEvent]:
    """Read events from the default stream using a simple cursor."""

    return poll_default_stream(last_id=last_id, block_ms=block_ms, count=count)


def create_consumer_group(group: str) -> None:
    """Ensure a consumer group exists for the default stream."""

    ensure_default_consumer_group(group)


def poll_consumer_group(
    *,
    group: str,
    consumer: str,
    block_ms: int = 1000,
    count: int = 10,
) -> List[StreamEvent]:
    """Pull events for a consumer group on the default stream."""

    return poll_default_consumer_group(
        group=group,
        consumer=consumer,
        block_ms=block_ms,
        count=count,
    )


def acknowledge_event(group: str, event_id: str) -> None:
    """Mark an event as processed for the default stream consumer group."""

    acknowledge_default_event(group, event_id)

