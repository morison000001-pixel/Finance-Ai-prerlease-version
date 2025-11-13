from pathlib import Path
from unittest import mock

import pytest

from analytics.parameter_sweep import (
    SweepCombination,
    build_exec_args,
    build_maven_command,
    resolve_maven_executable,
    run_sweep,
)


def test_build_exec_args_produces_expected_flags():
    combo = SweepCombination(
        symbol="SOLUSDT",
        lookback="90d",
        timeframe="1m",
        ml_threshold=0.6,
        use_synthetic=False,
        dataset=None,
        model_path=Path("ml/models/model.json"),
    )
    args = build_exec_args(combo, run_label="test-run")
    assert "--symbol=SOLUSDT" in args
    assert "--range=90d" in args
    assert "--timeframe=1m" in args
    assert "--exchange=BINANCE" in args
    normalized_args = args.replace("\\", "/")
    assert "--ml-model=ml/models/model.json" in normalized_args
    assert "--ml-threshold=0.6000" in args
    assert args.endswith("--run-label=test-run")


def test_resolve_maven_executable_prefers_override(tmp_path: Path):
    override = tmp_path / "custom" / "mvn"
    override.parent.mkdir(parents=True)
    override.touch()
    resolved = resolve_maven_executable(tmp_path, override)
    assert resolved == override


def test_run_sweep_dry_run(monkeypatch, tmp_path: Path):
    combo = SweepCombination(
        symbol="SOLUSDT",
        lookback="30d",
        timeframe="1m",
        ml_threshold=0.5,
        use_synthetic=True,
        dataset=None,
        model_path=None,
    )

    results = run_sweep(
        base_dir=tmp_path,
        combinations=[combo],
        dry_run=True,
        run_label_prefix="grid",
    )

    assert len(results) == 1
    assert results[0]["status"] == "DRY_RUN"


def test_build_maven_command_uses_default(tmp_path: Path):
    combo = SweepCombination(
        symbol="SOLUSDT",
        lookback="14d",
        timeframe="1m",
        ml_threshold=0.55,
        use_synthetic=True,
        dataset=None,
        model_path=None,
    )
    exec_args = build_exec_args(combo, run_label="label")
    command = build_maven_command(tmp_path, exec_args)
    assert command[3] == "exec:java"
    assert command[-1].startswith("-Dexec.args=")
