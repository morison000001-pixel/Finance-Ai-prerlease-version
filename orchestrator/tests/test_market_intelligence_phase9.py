import csv
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from orchestrator.plan_builder import Plan
from orchestrator.market_intelligence import attach_market_intelligence
from orchestrator.market_data import DatasetInfo


class _DatasetServiceStub:
    def __init__(self, dataset: DatasetInfo) -> None:
        self._dataset = dataset
        self.calls = 0

    def ensure_dataset(self, **_: object) -> DatasetInfo:
        self.calls += 1
        return self._dataset


def _build_plan(symbol: str = "SOLUSDT", timeframe: str = "1h", lookback: str = "30d") -> Plan:
    return Plan(
        plan_id="plan-1",
        jobs=[
            {
                "job_id": "job-1",
                "type": "Backtest",
                "runner": "java-ta4j",
                "payload": {
                    "symbol": symbol,
                    "timeframe": timeframe,
                    "dataset": {
                        "lookback": lookback,
                        "interval": timeframe,
                    },
                },
            }
        ],
        post_processors=[],
    )


def _write_dataset(tmp_path: Path, rows: int = 80) -> DatasetInfo:
    base = datetime(2025, 1, 1, tzinfo=timezone.utc)
    dataset_path = tmp_path / "sample_dataset.csv"
    with dataset_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["timestamp_iso", "open", "high", "low", "close", "volume", "trades"])
        price = 100.0
        for index in range(rows):
            timestamp = base + timedelta(hours=index)
            drift = 0.2 if index % 10 != 0 else -0.5
            high = price + 0.6
            low = price - 0.6
            close = price + drift
            volume = 1000 + (index * 5)
            writer.writerow([
                timestamp.isoformat(),
                f"{price:.2f}",
                f"{high:.2f}",
                f"{low:.2f}",
                f"{close:.2f}",
                f"{volume:.2f}",
                "120",
            ])
            price = close
    return DatasetInfo(
        symbol="SOLUSDT",
        interval="1h",
        lookback="30d",
        start_time=base,
        end_time=base + timedelta(hours=rows - 1),
        path=dataset_path,
        source="cache",
        duration_ms=0,
        rows=rows,
    )


def test_market_intelligence_generates_enriched_payload(tmp_path):
    dataset = _write_dataset(tmp_path)
    service = _DatasetServiceStub(dataset)
    plan = _build_plan()
    envelope = {
        "metadata": {
            "market_pulse": {
                "pulse": 62,
                "components": {"user_flow": 0.56},
            }
        },
        "artifacts": {},
    }
    behaviour_insights = {
        "metrics": {"execution_rate": 0.54},
        "sentiment_change": 0.18,
        "sentiment_direction": "UP",
    }

    attach_market_intelligence(
        envelope=envelope,
        plan=plan,
        behaviour_insights=behaviour_insights,
        dataset_service=service,
    )

    intel_artifacts = envelope["artifacts"].get("market_intelligence")
    assert intel_artifacts is not None
    assert intel_artifacts["instrument"]["bars_sampled"] == dataset.rows
    assert intel_artifacts["ta_sweep"]["trend_bias"] in {"BULLISH", "BEARISH", "NEUTRAL"}
    assert intel_artifacts["short_term_forecast"]["direction"] in {"UP", "DOWN", "SIDEWAYS"}
    assert intel_artifacts["whale_tracking"]["bias"] in {"ACCUMULATION", "DISTRIBUTION", "NEUTRAL"}

    intel_meta = envelope["metadata"].get("market_intelligence")
    assert intel_meta is not None
    assert "forecast" in intel_meta
    assert intel_meta["forecast_direction"] in {"UP", "DOWN", "SIDEWAYS"}
    assert service.calls == 1


def test_market_intelligence_handles_missing_dataset(monkeypatch):
    plan = _build_plan()
    envelope = {"metadata": {}, "artifacts": {}}

    # Ensure live fetch stays disabled for the test scope.
    monkeypatch.delenv("AI_MARKET_INTEL_FETCH_ENABLED", raising=False)

    attach_market_intelligence(
        envelope=envelope,
        plan=plan,
        behaviour_insights=None,
    )

    intel_artifacts = envelope["artifacts"].get("market_intelligence")
    assert intel_artifacts is not None
    assert intel_artifacts["instrument"]["bars_sampled"] == 0
    assert "Insufficient market data" in " ".join(intel_artifacts["ta_sweep"].get("notes", []))
    assert envelope["metadata"]["market_intelligence"]["forecast_direction"] in {"UP", "DOWN", "SIDEWAYS"}
