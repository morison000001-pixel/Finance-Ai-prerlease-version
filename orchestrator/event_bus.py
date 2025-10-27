"""Pluggable event bus adapters for orchestrator telemetry."""
from __future__ import annotations

import json
import logging
import os
from abc import ABC, abstractmethod
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

try:  # Optional dependency; redis is only required for the Redis adapter.
    import redis  # type: ignore
except Exception:  # pragma: no cover - import guard for environments without redis
    redis = None  # type: ignore


@dataclass(frozen=True)
class StreamEvent:
    """Represents an event read from the event bus."""

    stream: str
    event_id: str
    payload: Dict[str, Any]


class EventBusAdapter(ABC):
    """Minimal publishing/consuming contract used by orchestrator services."""

    @abstractmethod
    def publish(self, stream: str, payload: Dict[str, Any]) -> bool:
        """Publish ``payload`` onto ``stream``.

        Returns ``True`` when the event is accepted by the backend, ``False``
        when the backend is unavailable or rejects the message.
        """

    @abstractmethod
    def poll(
        self,
        stream: str,
        *,
        last_id: str = "0-0",
        block_ms: int = 1000,
        count: int = 10,
    ) -> List[StreamEvent]:
        """Return at most ``count`` events newer than ``last_id``.

        The adapter should block for up to ``block_ms`` milliseconds waiting for
        new events when none are immediately available.
        """

    def ensure_consumer_group(self, stream: str, group: str) -> None:
        """Create a consumer group if the backend supports it."""

    def poll_group(
        self,
        stream: str,
        *,
        group: str,
        consumer: str,
        block_ms: int = 1000,
        count: int = 10,
    ) -> List[StreamEvent]:
        """Fetch pending events for ``consumer`` within ``group``.

        Fallback implementation simply calls :meth:`poll`.
        """
        return self.poll(stream, last_id="0-0", block_ms=block_ms, count=count)

    def acknowledge(self, stream: str, group: str, event_id: str) -> None:
        """Acknowledge that ``event_id`` has been processed."""


class NoOpEventBus(EventBusAdapter):
    """Fallback adapter used when no backend is configured."""

    def publish(self, stream: str, payload: Dict[str, Any]) -> bool:  # noqa: D401
        logger.debug("NoOpEventBus.publish called for stream %%s", stream)
        return False

    def poll(
        self,
        stream: str,
        *,
        last_id: str = "0-0",
        block_ms: int = 1000,
        count: int = 10,
    ) -> List[StreamEvent]:  # noqa: D401
        logger.debug("NoOpEventBus.poll called for stream %%s", stream)
        return []


class RedisStreamEventBus(EventBusAdapter):
    """Redis Streams-backed adapter."""

    def __init__(
        self,
        *,
        url: str,
        maxlen: Optional[int] = None,
        ensure_ascii: bool = False,
        health_check_interval: int = 30,
    ) -> None:
        if redis is None:
            raise RuntimeError("redis package is not available")

        self._client = redis.from_url(  # type: ignore[arg-type]
            url,
            decode_responses=True,
            health_check_interval=health_check_interval,
        )
        self._maxlen = maxlen
        self._approximate = maxlen is not None
        self._ensure_ascii = ensure_ascii

    def publish(self, stream: str, payload: Dict[str, Any]) -> bool:  # noqa: D401
        body = json.dumps(payload, ensure_ascii=self._ensure_ascii)
        try:
            self._client.xadd(  # type: ignore[call-arg]
                stream,
                {"payload": body},
                maxlen=self._maxlen,
                approximate=self._approximate,
            )
            return True
        except Exception:  # pragma: no cover - defensive logging
            logger.exception("Failed to publish event to Redis stream %%s", stream)
            return False

    def poll(
        self,
        stream: str,
        *,
        last_id: str = "0-0",
        block_ms: int = 1000,
        count: int = 10,
    ) -> List[StreamEvent]:  # noqa: D401
        try:
            response = self._client.xread(  # type: ignore[call-arg]
                streams={stream: last_id},
                block=block_ms,
                count=count,
            )
        except Exception:  # pragma: no cover - defensive logging
            logger.exception("Failed polling Redis stream %%s", stream)
            return []

        events: List[StreamEvent] = []
        for stream_name, records in response or []:
            for event_id, fields in records:
                payload = _coerce_payload(fields)
                events.append(StreamEvent(stream=stream_name, event_id=event_id, payload=payload))
        return events

    def ensure_consumer_group(self, stream: str, group: str) -> None:  # noqa: D401
        try:
            self._client.xgroup_create(  # type: ignore[call-arg]
                stream,
                group,
                id="0-0",
                mkstream=True,
            )
        except Exception as exc:  # pragma: no cover - defensive logging
            message = str(exc)
            if "BUSYGROUP" in message:
                return
            logger.exception(
                "Failed creating consumer group %%s on stream %%s", group, stream
            )
            raise

    def poll_group(
        self,
        stream: str,
        *,
        group: str,
        consumer: str,
        block_ms: int = 1000,
        count: int = 10,
    ) -> List[StreamEvent]:  # noqa: D401
        try:
            response = self._client.xreadgroup(  # type: ignore[call-arg]
                groupname=group,
                consumername=consumer,
                streams={stream: ">"},
                count=count,
                block=block_ms,
            )
        except Exception:  # pragma: no cover - defensive logging
            logger.exception(
                "Failed polling Redis consumer group %%s on stream %%s", group, stream
            )
            return []

        events: List[StreamEvent] = []
        for stream_name, records in response or []:
            for event_id, fields in records:
                payload = _coerce_payload(fields)
                events.append(StreamEvent(stream=stream_name, event_id=event_id, payload=payload))
        return events

    def acknowledge(self, stream: str, group: str, event_id: str) -> None:  # noqa: D401
        try:
            self._client.xack(stream, group, event_id)  # type: ignore[call-arg]
        except Exception:  # pragma: no cover - defensive logging
            logger.exception(
                "Failed acknowledging Redis stream %%s event %%s in group %%s",
                stream,
                event_id,
                group,
            )


def _coerce_payload(fields: Dict[str, Any]) -> Dict[str, Any]:
    value = fields.get("payload")
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:  # pragma: no cover - defensive logging
            logger.warning("Received non-JSON payload from event stream")
            return {"payload": value}
    return dict(fields)


def _event_bus_backend() -> str:
    return os.getenv("AI_EVENT_BUS_BACKEND", "redis").lower()


def _redis_stream_name() -> str:
    return os.getenv("AI_EVENT_STREAM", "finance_ai_events")


@lru_cache(maxsize=1)
def get_event_bus_adapter() -> EventBusAdapter:
    """Return the configured event bus adapter (memoised)."""

    backend = _event_bus_backend()
    if backend == "redis":
        url = os.getenv("AI_EVENT_STREAM_URL")
        if not url or redis is None:
            logger.warning("Redis event bus selected but AI_EVENT_STREAM_URL is missing")
            return NoOpEventBus()

        maxlen_value = os.getenv("AI_EVENT_STREAM_MAXLEN")
        maxlen: Optional[int] = None
        if maxlen_value:
            try:
                maxlen = int(maxlen_value)
            except ValueError:
                logger.warning("Invalid AI_EVENT_STREAM_MAXLEN value: %s", maxlen_value)

        try:
            return RedisStreamEventBus(url=url, maxlen=maxlen)
        except Exception:  # pragma: no cover - defensive logging
            logger.exception("Failed to initialise RedisStreamEventBus; falling back to NoOp")
            return NoOpEventBus()

    if backend not in {"noop", "disabled"}:
        logger.warning("Unknown AI_EVENT_BUS_BACKEND '%s'; defaulting to noop", backend)
    return NoOpEventBus()


def reset_event_bus_adapter() -> None:
    """Clear the adapter cache (primarily for tests)."""

    get_event_bus_adapter.cache_clear()  # type: ignore[attr-defined]


def publish_to_default_stream(payload: Dict[str, Any]) -> bool:
    stream = _redis_stream_name()
    return get_event_bus_adapter().publish(stream, payload)


def poll_default_stream(
    *,
    last_id: str = "0-0",
    block_ms: int = 1000,
    count: int = 10,
) -> List[StreamEvent]:
    stream = _redis_stream_name()
    return get_event_bus_adapter().poll(stream, last_id=last_id, block_ms=block_ms, count=count)


def ensure_default_consumer_group(group: str) -> None:
    stream = _redis_stream_name()
    get_event_bus_adapter().ensure_consumer_group(stream, group)


def poll_default_consumer_group(
    *,
    group: str,
    consumer: str,
    block_ms: int = 1000,
    count: int = 10,
) -> List[StreamEvent]:
    stream = _redis_stream_name()
    return get_event_bus_adapter().poll_group(
        stream,
        group=group,
        consumer=consumer,
        block_ms=block_ms,
        count=count,
    )


def acknowledge_default_event(group: str, event_id: str) -> None:
    stream = _redis_stream_name()
    get_event_bus_adapter().acknowledge(stream, group, event_id)
