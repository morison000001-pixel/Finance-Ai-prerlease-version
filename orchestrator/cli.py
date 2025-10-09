"""CLI entry point for the rule-based prompt orchestrator."""
from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Iterable

from .audit import write_audit_entry
from .intent_router import interpret_prompt
from .plan_builder import build_plan
from .executor import execute_plan, ExecutionError
from .response_schema import build_response_envelope


def parse_args(argv: Iterable[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Prompt orchestrator prototype")
    parser.add_argument("prompt", help="Natural language prompt to interpret")
    parser.add_argument("--user", help="User identifier", default="demo-user")
    parser.add_argument("--pretty", action="store_true", help="Pretty-print JSON output")
    parser.add_argument(
        "--save",
        type=Path,
        help="Optionally persist the plan JSON for inspection",
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Execute the generated plan immediately",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Skip execution while still returning the plan",
    )
    parser.add_argument(
        "--synthetic",
        action="store_true",
        help="Force dataset source to synthetic for quick local runs",
    )
    return parser.parse_args(argv)


def main(argv: Iterable[str] | None = None) -> int:
    args = parse_args(argv)
    request_started = datetime.now(tz=UTC)
    result = interpret_prompt(args.prompt)
    plan = build_plan(result, user_id=args.user)

    if args.synthetic:
        for job in plan.jobs:
            payload = job.get("payload", {})
            dataset = payload.setdefault("dataset", {})
            dataset["source"] = "synthetic"
            dataset["lookback"] = "3d"

    execution = None

    if args.execute or args.dry_run:
        try:
            execution = execute_plan(plan, dry_run=args.dry_run)
        except ExecutionError as exc:
            execution = {
                "status": "FAILED",
                "jobs": [],
                "post_processors": plan.post_processors,
                "errors": [{"code": "ExecutionError", "message": str(exc)}],
            }

    data_fetch = execution.get("data_fetch") if execution else None

    envelope = build_response_envelope(
        prompt=args.prompt,
        user_id=args.user,
        intent=result,
        plan=plan,
        execution=execution,
        started_at=request_started,
        finished_at=datetime.now(tz=UTC),
        data_fetch=data_fetch,
        flags={
            "dry_run": args.dry_run,
            "execute": args.execute,
            "synthetic": args.synthetic,
        },
    )

    data = json.dumps(envelope, indent=2 if args.pretty else None)
    print(data)

    if args.save:
        args.save.parent.mkdir(parents=True, exist_ok=True)
        args.save.write_text(data + "\n", encoding="utf-8")

    write_audit_entry(envelope, base_dir=Path(__file__).resolve().parent)

    return 0


def _prefetch_market_data(plan) -> list[dict]:
    service = BinanceDataService()
    reports: list[dict] = []
    seen: set[tuple[str, str, str, str]] = set()

    for job in plan.jobs:
        payload = job.get("payload", {})
        dataset = payload.get("dataset", {})
        if dataset.get("source", "binance").lower() != "binance":
            continue

        symbol = payload.get("symbol") or "SOLUSDT"
        interval = payload.get("timeframe", "1m")
        lookback = dataset.get("lookback", "1y")
        end_value = dataset.get("end_time")
        end_dt = None
        if isinstance(end_value, str) and end_value:
            try:
                end_dt = datetime.fromisoformat(end_value)
            except ValueError:
                end_dt = None

        key = (symbol.upper(), interval.lower(), lookback, end_dt.isoformat() if end_dt else "")


if __name__ == "__main__":
    raise SystemExit(main())

