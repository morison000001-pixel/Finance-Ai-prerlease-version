"""Publish Solana backtest automation requests onto the event bus."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Dict, Optional
from uuid import uuid4

from .event_stream import publish_event
from .conversation.models import BacktestKind

logger = logging.getLogger(__name__)


class BacktestRequestError(RuntimeError):
    """Raised when a backtest request payload is invalid."""

    def __init__(self, message: str, *, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


@dataclass(slots=True)
class BacktestRequestResult:
    request_id: str
    event_published: bool
    kind: BacktestKind
    symbol: str
    timeframe: str
    metadata: Dict[str, Any]


def _normalize_symbol(symbol: str) -> str:
    cleaned = symbol.strip().upper()
    if not cleaned:
        raise BacktestRequestError("symbol is required")
    return cleaned


def _normalize_timeframe(timeframe: str) -> str:
    value = timeframe.strip()
    if not value:
        raise BacktestRequestError("timeframe is required")
    return value


def submit_backtest_request(
    *,
    kind: BacktestKind,
    symbol: str,
    timeframe: str,
    dataset_path: Optional[str] = None,
    lookback: Optional[str] = None,
    options: Optional[Dict[str, Any]] = None,
    conversation_id: Optional[str] = None,
    user_id: Optional[str] = None,
) -> BacktestRequestResult:
    normalized_symbol = _normalize_symbol(symbol)
    normalized_timeframe = _normalize_timeframe(timeframe)

    if kind in {BacktestKind.SOLANA_SCALPER, BacktestKind.SOLANA_REVERSAL} and not lookback:
        raise BacktestRequestError("lookback is required for Solana backtests")

    request_id = f"bt-{uuid4()}"
    requested_at = datetime.now(tz=UTC).isoformat()

    payload: Dict[str, Any] = {
        "type": "backtests.requested",
        "version": "1.0",
        "payload": {
            "request_id": request_id,
            "kind": kind.value,
            "symbol": normalized_symbol,
            "timeframe": normalized_timeframe,
            "dataset_path": dataset_path,
            "lookback": lookback,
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
        logger.warning("Event bus rejected backtest request %s", request_id)

    metadata = {
        "requested_at": requested_at,
        "dataset_path": dataset_path,
        "lookback": lookback,
    }

    return BacktestRequestResult(
        request_id=request_id,
        event_published=event_published,
        kind=kind,
        symbol=normalized_symbol,
        timeframe=normalized_timeframe,
        metadata=metadata,
    )
