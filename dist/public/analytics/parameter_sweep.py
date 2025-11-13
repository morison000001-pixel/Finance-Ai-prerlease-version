"""Parameter sweep utilities for TA4J backtests.

This module provides a lightweight grid-search runner that executes the
``SolanaScalperBacktest`` Java entry point multiple times with varying
parameters.  It focuses on strategy exploration for symbol, lookback window,
ML filter threshold, and timeframe combinations.  Results are written to a JSON
summary for downstream analytics or ingestion.
"""
from __future__ import annotations

import argparse
import itertools
import json
import os
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterable, List, Sequence, Tuple

DEFAULT_MAVEN_DIR = Path("apache-maven-3.9.6")
DEFAULT_RUN_LABEL = "sweep"


@dataclass(frozen=True)
class SweepCombination:
    symbol: str
    lookback: str
    timeframe: str
    ml_threshold: float
    use_synthetic: bool
    dataset: Path | None
    model_path: Path | None

    def run_label(self, prefix: str, index: int) -> str:
        normalized_symbol = self.symbol.lower().replace("/", "-")
        normalized_timeframe = self.timeframe.lower()
        normalized_lookback = self.lookback.lower()
        return f"{prefix}-{index:03d}-{normalized_symbol}-{normalized_timeframe}-{normalized_lookback}"


def build_exec_args(combo: SweepCombination, *, run_label: str) -> str:
    args = [f"--symbol={combo.symbol}"]
    args.append(f"--range={combo.lookback}")
    args.append(f"--timeframe={combo.timeframe}")

    if combo.use_synthetic:
        args.append("--synthetic")
    else:
        args.append("--exchange=BINANCE")

    if combo.dataset:
        args.append(f"--dataset={combo.dataset}")

    if combo.model_path:
        args.append(f"--ml-model={combo.model_path}")

    args.append(f"--ml-threshold={combo.ml_threshold:.4f}")
    args.append(f"--run-label={run_label}")
    return " ".join(args)


def resolve_maven_executable(base_dir: Path, override: Path | None = None) -> Path:
    if override:
        return override

    suffix = "mvn.cmd" if os.name == "nt" else "mvn"
    bundled = base_dir / DEFAULT_MAVEN_DIR / DEFAULT_MAVEN_DIR.name / "bin" / suffix
    if bundled.exists():
        return bundled

    return Path(suffix)


def build_maven_command(base_dir: Path, exec_args: str, *, maven_path: Path | None = None) -> List[str]:
    mvn_exec = resolve_maven_executable(base_dir, maven_path)
    return [
        str(mvn_exec),
        "-pl",
        "ta4j-examples",
        "exec:java",
        f"-Dexec.args={exec_args}",
    ]


def run_sweep(
    *,
    base_dir: Path,
    combinations: Sequence[SweepCombination],
    run_label_prefix: str = DEFAULT_RUN_LABEL,
    dry_run: bool = False,
    maven_executable: Path | None = None,
    summary_path: Path | None = None,
) -> List[Dict[str, object]]:
    base_dir = base_dir.resolve()
    results: List[Dict[str, object]] = []

    for index, combo in enumerate(combinations, start=1):
        run_label = combo.run_label(run_label_prefix, index)
        exec_args = build_exec_args(combo, run_label=run_label)
        command = build_maven_command(base_dir, exec_args, maven_path=maven_executable)

        if dry_run:
            results.append(
                {
                    "run_label": run_label,
                    "command": command,
                    "status": "DRY_RUN",
                }
            )
            continue

        process = subprocess.run(
            command,
            cwd=base_dir,
            capture_output=True,
            text=True,
        )

        result = {
            "run_label": run_label,
            "command": command,
            "returncode": process.returncode,
            "stdout": process.stdout,
            "stderr": process.stderr,
            "timestamp": datetime.utcnow().isoformat() + "Z",
        }
        if process.returncode == 0:
            result["status"] = "SUCCEEDED"
        else:
            result["status"] = "FAILED"
        results.append(result)

    if summary_path:
        summary_path.parent.mkdir(parents=True, exist_ok=True)
        summary_payload = {
            "generated_at": datetime.utcnow().isoformat() + "Z",
            "results": results,
        }
        summary_path.write_text(json.dumps(summary_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    return results


def _build_combinations(args: argparse.Namespace) -> List[SweepCombination]:
    dataset = Path(args.dataset) if args.dataset else None
    model_path = Path(args.model_path) if args.model_path else None
    combinations = []
    for symbol, lookback, timeframe, threshold in itertools.product(
        args.symbols,
        args.lookbacks,
        args.timeframes,
        args.ml_thresholds,
    ):
        combinations.append(
            SweepCombination(
                symbol=symbol,
                lookback=lookback,
                timeframe=timeframe,
                ml_threshold=threshold,
                use_synthetic=args.synthetic,
                dataset=dataset,
                model_path=model_path,
            )
        )
    return combinations


def _parse_args(argv: Iterable[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run TA4J backtest parameter sweeps")
    parser.add_argument("--base-dir", type=Path, default=Path.cwd(), help="Project root directory")
    parser.add_argument("--symbols", nargs="+", default=["SOLUSDT"], help="Symbols to backtest")
    parser.add_argument("--lookbacks", nargs="+", default=["90d"], help="Lookback windows (e.g. 30d 60d 90d)")
    parser.add_argument("--timeframes", nargs="+", default=["1m"], help="Primary timeframe granularity")
    parser.add_argument("--ml-thresholds", nargs="+", type=float, default=[0.55], help="ML thresholds to evaluate")
    parser.add_argument("--synthetic", action="store_true", help="Use synthetic dataset instead of Binance")
    parser.add_argument("--dataset", help="Optional CSV dataset override")
    parser.add_argument("--model-path", help="Optional ML model path override")
    parser.add_argument(
        "--run-label-prefix",
        default=DEFAULT_RUN_LABEL,
        help="Prefix applied to run labels exported with datasets",
    )
    parser.add_argument("--dry-run", action="store_true", help="Print commands without executing")
    parser.add_argument("--summary", type=Path, help="Optional JSON summary output path")
    parser.add_argument("--maven", type=Path, help="Optional explicit path to mvn executable")
    return parser.parse_args(list(argv))


def main(argv: Iterable[str] | None = None) -> int:
    args = _parse_args(argv or sys.argv[1:])
    combinations = _build_combinations(args)
    results = run_sweep(
        base_dir=args.base_dir,
        combinations=combinations,
        run_label_prefix=args.run_label_prefix,
        dry_run=args.dry_run,
        maven_executable=args.maven,
        summary_path=args.summary,
    )

    for result in results:
        status = result.get("status")
        run_label = result.get("run_label")
        print(f"[{status}] {run_label}")  # noqa: T201
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
