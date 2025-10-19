"""CLI entry point for the rule-based prompt orchestrator."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Iterable, List

from .behaviour import BehaviourStore
from .followup_worker import FollowUpWorker
from .guardrails import GuardrailViolation
from .service import orchestrate_prompt


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Finance-AI orchestration toolkit")
    subparsers = parser.add_subparsers(dest="command", metavar="command")

    chat = subparsers.add_parser("chat", help="Interpret a natural-language prompt")
    chat.add_argument("prompt", help="Natural language prompt to interpret")
    chat.add_argument("--user", help="User identifier", default="demo-user")
    chat.add_argument("--pretty", action="store_true", help="Pretty-print JSON output")
    chat.add_argument(
        "--save",
        type=Path,
        help="Optionally persist the plan JSON for inspection",
    )
    chat.add_argument(
        "--execute",
        action="store_true",
        help="Execute the generated plan immediately",
    )
    chat.add_argument(
        "--dry-run",
        action="store_true",
        help="Skip execution while still returning the plan",
    )
    chat.add_argument(
        "--synthetic",
        action="store_true",
        help="Force dataset source to synthetic for quick local runs",
    )
    chat.add_argument(
        "--override-cooldown",
        action="store_true",
        help="Ignore active psychology cooldowns and execute anyway",
    )

    followups = subparsers.add_parser(
        "coach-followups",
        help="Dispatch pending coach follow-up messages",
    )
    followups.add_argument(
        "--limit",
        type=int,
        default=20,
        help="Maximum number of follow-ups to process in this run",
    )
    followups.add_argument(
        "--before",
        help="ISO8601 cutoff timestamp; defaults to current time",
    )
    followups.add_argument(
        "--dry-run",
        action="store_true",
        help="Fetch and display follow-ups without marking them delivered",
    )
    followups.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress detailed JSON output (only counts will be shown)",
    )

    return parser


def parse_args(argv: Iterable[str] | None = None) -> argparse.Namespace:
    parser = _build_parser()
    if argv is None:
        argv = sys.argv[1:]
    args_list: List[str] = list(argv)

    known_commands = {"chat", "coach-followups"}
    if args_list and args_list[0] not in known_commands:
        args_list = ["chat", *args_list]

    if not args_list:
        parser.print_help()
        raise SystemExit(1)

    return parser.parse_args(args_list)


def _run_chat(args: argparse.Namespace) -> int:
    try:
        envelope = orchestrate_prompt(
            args.prompt,
            user_id=args.user,
            execute=args.execute,
            dry_run=args.dry_run,
            synthetic=args.synthetic,
            audit=True,
            audit_base_dir=Path(__file__).resolve().parent,
            override_cooldown=args.override_cooldown,
            signal_disclaimer_acknowledged=True,
        )
    except GuardrailViolation as exc:
        payload = {
            "error": exc.code,
            "message": str(exc),
            "details": exc.details,
        }
        print(json.dumps(payload, indent=2 if args.pretty else None), file=sys.stderr)
        return 2

    data = json.dumps(envelope, indent=2 if args.pretty else None)
    print(data)

    if args.save:
        args.save.parent.mkdir(parents=True, exist_ok=True)
        args.save.write_text(data + "\n", encoding="utf-8")

    return 0


def _run_coach_followups(args: argparse.Namespace) -> int:
    store = BehaviourStore.from_env()
    if store is None:
        raise SystemExit("Behaviour store not configured; set AI_BEHAVIOUR_STORE_PATH")

    dispatched: List[dict] = []

    def _dispatcher(record: dict) -> bool:
        dispatched.append(record)
        if not args.quiet:
            print(json.dumps(record, ensure_ascii=False))
        return True

    worker = FollowUpWorker(
        store=store,
        dispatcher=_dispatcher,
        batch_size=args.limit,
        before=args.before,
        auto_mark_sent=not args.dry_run,
    )
    worker.run_once()

    total = len(dispatched)
    if args.quiet:
        print(json.dumps({"processed": total}, ensure_ascii=False))

    return 0


def main(argv: Iterable[str] | None = None) -> int:
    args = parse_args(argv)
    if args.command == "coach-followups":
        return _run_coach_followups(args)
    return _run_chat(args)
if __name__ == "__main__":
    raise SystemExit(main())

