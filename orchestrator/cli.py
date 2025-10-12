"""CLI entry point for the rule-based prompt orchestrator."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Iterable

from .service import orchestrate_prompt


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
    parser.add_argument(
        "--override-cooldown",
        action="store_true",
        help="Ignore active psychology cooldowns and execute anyway",
    )
    return parser.parse_args(argv)


def main(argv: Iterable[str] | None = None) -> int:
    args = parse_args(argv)
    envelope = orchestrate_prompt(
        args.prompt,
        user_id=args.user,
        execute=args.execute,
        dry_run=args.dry_run,
        synthetic=args.synthetic,
        audit=True,
        audit_base_dir=Path(__file__).resolve().parent,
        override_cooldown=args.override_cooldown,
    )

    data = json.dumps(envelope, indent=2 if args.pretty else None)
    print(data)

    if args.save:
        args.save.parent.mkdir(parents=True, exist_ok=True)
        args.save.write_text(data + "\n", encoding="utf-8")

    return 0
if __name__ == "__main__":
    raise SystemExit(main())

