"""Publish dataset acquisition requests onto the orchestrator event bus."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Dict, Optional
from uuid import uuid4

from .event_stream import publish_event
from .conversation.models import DatasetProvider

logger = logging.getLogger(__name__)


class DatasetRequestError(RuntimeError):
    """Raised when a dataset acquisition request is invalid."""

    def __init__(self, message: str, *, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


@dataclass(slots=True)
class DatasetRequestResult:
    request_id: str
    event_published: bool
    provider: DatasetProvider
    symbol: str
    timeframe: str
    start: str
    end: str
    metadata: Dict[str, Any]


def _normalize_boundary(value: str, *, label: str) -> str:
    if not value:
        raise DatasetRequestError(f"{label} boundary is required")

    candidate = value.strip()
    try:
        # Prefer strict ISO 8601 parsing; fall back to YYYY-MM convenience.
        normalized = datetime.fromisoformat(candidate)
    except ValueError:
        try:
            normalized = datetime.strptime(candidate, "%Y-%m")
        except ValueError as exc:  # pragma: no cover - defensive branch
            raise DatasetRequestError(
                f"{label} boundary '{value}' is not a valid ISO date (expected YYYY-MM or YYYY-MM-DD)"
            ) from exc

    if normalized.tzinfo is None:
        normalized = normalized.replace(tzinfo=UTC)

    return normalized.astimezone(UTC).date().isoformat()


def submit_dataset_request(
    *,
    provider: DatasetProvider,
    symbol: str,
    timeframe: str,
    start: str,
    end: str,
    options: Optional[Dict[str, Any]] = None,
    conversation_id: Optional[str] = None,
    user_id: Optional[str] = None,
) -> DatasetRequestResult:
    if not symbol:
        raise DatasetRequestError("symbol is required")
    if not timeframe:
        raise DatasetRequestError("timeframe is required")

    normalized_start = _normalize_boundary(start, label="start")
    normalized_end = _normalize_boundary(end, label="end")

    if normalized_start > normalized_end:
        raise DatasetRequestError("start boundary must be before or equal to end boundary")

    request_id = f"ds-{uuid4()}"
    requested_at = datetime.now(tz=UTC).isoformat()

    payload: Dict[str, Any] = {
        "type": "datasets.requested",
        "version": "1.0",
        "payload": {
            "request_id": request_id,
            "provider": provider.value,
            "symbol": symbol.upper(),
            "timeframe": timeframe,
            "start": normalized_start,
            "end": normalized_end,
            "options": dict(options or {}),
            "requested_at": requested_at,
        },
    }

    if conversation_id:
        payload["payload"]["conversation_id"] = conversation_id
    if user_id:
        payload["payload"]["user_id"] = user_id

    event_published = publish_event(payload)
    if not event_published:
        logger.warning("Event bus rejected dataset request %s", request_id)

    metadata = {
        "requested_at": requested_at,
    }

    return DatasetRequestResult(
        request_id=request_id,
        event_published=event_published,
        provider=provider,
        symbol=symbol.upper(),
        timeframe=timeframe,
        start=normalized_start,
        end=normalized_end,
        metadata=metadata,
    )