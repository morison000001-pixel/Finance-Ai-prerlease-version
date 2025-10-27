"""Simple Redis Stream worker for orchestrator event processing."""
from __future__ import annotations

import argparse
import json
import logging
import signal
import sys
import time
from typing import Callable, Optional

from .event_stream import (
    StreamEvent,
    acknowledge_event,
    create_consumer_group,
    poll_consumer_group,
)

logger = logging.getLogger(__name__)

EventHandler = Callable[[StreamEvent], bool]


class EventWorker:
    """Polls the configured event stream and hands events to a callback."""

    def __init__(
        self,
        *,
        group: str,
        consumer: str,
        handler: EventHandler,
        block_ms: int = 1000,
        poll_batch: int = 20,
        idle_sleep: float = 1.0,
        auto_ack: bool = True,
    ) -> None:
        self._group = group
        self._consumer = consumer
        self._handler = handler
        self._block_ms = max(100, block_ms)
        self._poll_batch = max(1, poll_batch)
        self._idle_sleep = max(0.0, idle_sleep)
        self._auto_ack = auto_ack
        self._stopped = False

    def stop(self) -> None:
        self._stopped = True

    def run(self) -> None:
        create_consumer_group(self._group)

        while not self._stopped:
            events = poll_consumer_group(
                group=self._group,
                consumer=self._consumer,
                block_ms=self._block_ms,
                count=self._poll_batch,
            )
            if not events:
                time.sleep(self._idle_sleep)
                continue

            for event in events:
                try:
                    handled = bool(self._handler(event))
                except Exception:  # pragma: no cover - defensive logging
                    logger.exception("Event handler raised an exception")
                    handled = False

                if handled and self._auto_ack:
                    acknowledge_event(self._group, event.event_id)


def _print_event(event: StreamEvent) -> bool:
    payload = json.dumps(event.payload, ensure_ascii=False)
    print(f"[{event.stream}] {event.event_id}: {payload}")
    return True


def _configure_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Finance-AI event stream worker")
    parser.add_argument("group", help="Consumer group name")
    parser.add_argument("consumer", help="Consumer name")
    parser.add_argument("--block-ms", type=int, default=1000, help="Poll timeout in milliseconds")
    parser.add_argument("--batch", type=int, default=20, help="Number of events to fetch per poll")
    parser.add_argument("--idle-sleep", type=float, default=1.0, help="Sleep time when no events were received")
    parser.add_argument("--no-ack", action="store_true", help="Disable automatic acknowledgements")
    parser.add_argument("--verbose", action="store_true", help="Enable debug logging")
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    _configure_logging(args.verbose)

    worker = EventWorker(
        group=args.group,
        consumer=args.consumer,
        handler=_print_event,
        block_ms=args.block_ms,
        poll_batch=args.batch,
        idle_sleep=args.idle_sleep,
        auto_ack=not args.no_ack,
    )

    stop_requested = False

    def _handle_signal(signum: int, frame: Optional[object]) -> None:  # noqa: ARG001
        nonlocal stop_requested
        if stop_requested:
            logger.warning("Second termination signal received; exiting immediately")
            sys.exit(1)
        stop_requested = True
        worker.stop()

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    try:
        worker.run()
    except KeyboardInterrupt:  # pragma: no cover - CLI convenience
        logger.info("Interrupted; shutting down")
    return 0


if __name__ == "__main__":  # pragma: no cover - CLI entrypoint
    raise SystemExit(main())
