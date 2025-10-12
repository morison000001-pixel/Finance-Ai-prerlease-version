"""Background worker helpers for dispatching coach follow-up messages."""
from __future__ import annotations

import logging
import time
from datetime import UTC, datetime
from typing import Any, Callable, Dict, List, Optional

from .behaviour import BehaviourStore

logger = logging.getLogger(__name__)

Dispatcher = Callable[[Dict[str, Any]], bool]
StopCondition = Callable[[], bool]
NowFactory = Callable[[], datetime]


class FollowUpWorker:
    """Utility for polling pending coach follow-ups and marking them delivered."""

    def __init__(
        self,
        *,
        store: BehaviourStore,
        dispatcher: Dispatcher,
        batch_size: int = 20,
        before: Optional[str] = None,
        auto_mark_sent: bool = True,
        now_factory: NowFactory | None = None,
    ) -> None:
        self._store = store
        self._dispatcher = dispatcher
        self._batch_size = max(1, batch_size)
        self._before = before
        self._auto_mark_sent = auto_mark_sent
        self._now_factory = now_factory or (lambda: datetime.now(tz=UTC))

    def run_once(self) -> List[Dict[str, Any]]:
        cutoff = self._before or self._now_factory().isoformat()
        pending = self._store.fetch_due_follow_ups(before=cutoff, limit=self._batch_size)
        dispatched: List[Dict[str, Any]] = []

        for record in pending:
            try:
                should_mark = bool(self._dispatcher(record))
            except Exception as exc:  # pragma: no cover - defensive logging
                logger.exception("Follow-up dispatcher raised an exception", exc_info=exc)
                continue

            dispatched.append(record)
            if not should_mark or not self._auto_mark_sent:
                continue

            follow_up_id = record["id"]
            try:
                self._store.mark_follow_up_sent(follow_up_id)
                updated = self._store.get_follow_up_by_id(follow_up_id)
                if updated is not None:
                    dispatched[-1] = updated
            except Exception:  # pragma: no cover - defensive logging
                logger.exception("Failed to mark follow-up %s as sent", follow_up_id)

        return dispatched

    def run_loop(
        self,
        *,
        interval_seconds: int = 60,
        stop_condition: Optional[StopCondition] = None,
    ) -> None:
        if interval_seconds < 1:
            interval_seconds = 1

        while True:
            self.run_once()
            if stop_condition and stop_condition():
                break
            time.sleep(interval_seconds)
