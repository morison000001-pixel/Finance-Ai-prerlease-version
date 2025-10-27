"""Bridge signal execution requests to ta4j-service and the event bus."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Dict, Optional

from .event_stream import publish_event
from .indicator_registry import IndicatorDefinition, IndicatorRegistry, load_registry
from .ta4j_client import (
    SignalExecutionRequestPayload,
    SignalExecutionResponsePayload,
    Ta4jServiceError,
    request_signal_execution,
)

logger = logging.getLogger(__name__)


class SignalExecutionError(RuntimeError):
    """Raised when a signal execution request cannot be fulfilled."""

    def __init__(self, message: str, *, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


@dataclass(slots=True)
class SignalExecutionJob:
    """Represents an accepted signal execution job."""

    job_id: str
    status: str
    indicator_id: str
    symbol: str
    timeframe: str
    parameters: Dict[str, Any]
    requested_at: datetime
    event_published: bool
    metadata: Dict[str, Any]


def _resolve_indicator(indicator_id: str, registry: IndicatorRegistry) -> IndicatorDefinition:
    try:
        return registry.get(indicator_id)
    except KeyError as exc:  # pragma: no cover - defensive fallback
        raise SignalExecutionError(
            f"Indicator '{indicator_id}' is not registered",
            status_code=404,
        ) from exc


def _validate_timeframe(indicator: IndicatorDefinition, timeframe: str) -> None:
    if not indicator.supported_timeframes:
        return
    if timeframe.lower() not in indicator.supported_timeframes:
        logger.info(
            "Timeframe %s not explicitly supported by indicator %s (supported=%s)",
            timeframe,
            indicator.id,
            indicator.supported_timeframes,
        )


def submit_signal_execution(
    *,
    indicator_id: str,
    symbol: str,
    timeframe: str,
    parameters: Optional[Dict[str, Any]] = None,
    conversation_id: Optional[str] = None,
    user_id: Optional[str] = None,
    base_url: Optional[str] = None,
    timeout: Optional[float] = None,
) -> SignalExecutionJob:
    """Send a signal execution request to ta4j-service and enqueue telemetry."""

    registry = load_registry()
    indicator = _resolve_indicator(indicator_id, registry)
    _validate_timeframe(indicator, timeframe)

    payload = SignalExecutionRequestPayload(
        indicator_id=indicator.id,
        timeframe=timeframe,
        symbol=symbol,
        parameters=dict(parameters or {}),
    )

    try:
        response = request_signal_execution(
            payload,
            base_url=base_url,
            timeout=timeout,
        )
    except Ta4jServiceError as exc:
        logger.warning("ta4j-service rejected signal %s: %s", indicator_id, exc)
        raise SignalExecutionError(str(exc), status_code=503) from exc

    requested_at = datetime.now(tz=UTC)

    metadata = {
        "name": indicator.name,
        "category": indicator.category,
        "tags": list(indicator.tags),
        "ta4j_class": indicator.ta4j_class,
    }

    event_payload: Dict[str, Any] = {
        "type": "signals.execution.requested",
        "version": "1.0",
        "payload": {
            "job_id": response.job_id,
            "status": response.status,
            "indicator_id": indicator.id,
            "symbol": symbol,
            "timeframe": timeframe,
            "parameters": payload.parameters,
            "requested_at": requested_at.isoformat(),
            "metadata": metadata,
        },
    }
    if conversation_id:
        event_payload["payload"]["conversation_id"] = conversation_id
    if user_id:
        event_payload["payload"]["user_id"] = user_id

    event_published = publish_event(event_payload)
    if not event_published:
        logger.warning(
            "Event bus rejected signal execution event for job %s", response.job_id
        )

    return SignalExecutionJob(
        job_id=response.job_id,
        status=response.status,
        indicator_id=indicator.id,
        symbol=symbol,
        timeframe=timeframe,
        parameters=payload.parameters,
        requested_at=requested_at,
        event_published=event_published,
        metadata=metadata,
    )