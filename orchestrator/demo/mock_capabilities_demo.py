"""Mock demonstration for Phase 8 and Phase 9 capabilities using synthetic data."""
from __future__ import annotations

import csv
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Dict, List

from orchestrator.market_data import DatasetInfo
from orchestrator.market_intelligence import attach_market_intelligence
from orchestrator.plan_builder import Plan
from orchestrator.psychology.bias import BiasFlag, detect_biases
from orchestrator.psychology.conditioning import generate_conditioning_plan
from orchestrator.psychology.score import compute_psychology_score


class _DatasetServiceStub:
    def __init__(self, dataset: DatasetInfo) -> None:
        self._dataset = dataset
        self.calls: int = 0

    def ensure_dataset(self, **_: object) -> DatasetInfo:
        self.calls += 1
        return self._dataset


def _write_mock_dataset(path: Path, rows: int = 60) -> DatasetInfo:
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    price = 100.0
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["timestamp_iso", "open", "high", "low", "close", "volume", "trades"])
        for index in range(rows):
            timestamp = start + timedelta(hours=index)
            drift = (index % 6) * 0.08 - 0.18
            seasonal = 0.35 if index % 5 != 0 else -0.25
            close_price = price + drift + seasonal
            high = max(price, close_price) + 0.45
            low = min(price, close_price) - 0.45
            volume = 950 + index * 7
            trades = 120 + (index % 11) * 5
            writer.writerow([
                timestamp.isoformat(),
                f"{price:.2f}",
                f"{high:.2f}",
                f"{low:.2f}",
                f"{close_price:.2f}",
                f"{volume:.2f}",
                f"{trades}",
            ])
            price = close_price

    return DatasetInfo(
        symbol="SOLUSDT",
        interval="1h",
        lookback="30d",
        start_time=start,
        end_time=start + timedelta(hours=rows - 1),
        path=path,
        source="mock",
        duration_ms=0,
        rows=rows,
    )


def _build_mock_plan() -> Plan:
    return Plan(
        plan_id="mock-plan",
        jobs=[
            {
                "job_id": "mock-job",
                "type": "Backtest",
                "runner": "java-ta4j",
                "payload": {
                    "symbol": "SOLUSDT",
                    "timeframe": "1h",
                    "dataset": {"lookback": "30d", "interval": "1h"},
                    "strategy": {
                        "metadata": {
                            "meta_evaluation": {"score": 0.68},
                            "indicator_combinations": [
                                {"features": ["ema", "rsi"], "score": 0.65},
                            ],
                        }
                    },
                },
            }
        ],
        post_processors=[],
    )


def _pretty_biases(flags: List[BiasFlag]) -> List[Dict[str, str]]:
    return [
        {
            "bias": flag.bias,
            "severity": flag.severity,
            "rationale": flag.rationale,
        }
        for flag in flags
    ]


def run_demo() -> Dict[str, object]:
    output: Dict[str, object] = {}
    plan = _build_mock_plan()
    behaviour_profile = {
        "prompts_total": 14,
        "executions_total": 11,
        "executions_failed": 4,
    }
    behaviour_insights = {
        "metrics": {
            "execution_rate": 0.62,
            "failure_rate": 0.24,
        },
        "sentiment_change": -0.12,
        "sentiment_direction": "DOWN",
    }

    with TemporaryDirectory() as tmpdir:
        dataset_path = Path(tmpdir) / "mock_dataset.csv"
        dataset_info = _write_mock_dataset(dataset_path)
        dataset_service = _DatasetServiceStub(dataset_info)

        envelope = {
            "metadata": {
                "market_pulse": {
                    "pulse": 58,
                    "components": {"user_flow": 0.55, "sentiment": 0.52},
                }
            },
            "artifacts": {},
        }

        attach_market_intelligence(
            envelope=envelope,
            plan=plan,
            behaviour_insights=behaviour_insights,
            dataset_service=dataset_service,
        )
        output["market_intelligence"] = envelope["artifacts"].get("market_intelligence")

        prompt_text = "Need to jump in now before the price runs away"
        memory_overview = {
            "mood_histogram": {"FRUSTRATED": 3, "NEUTRAL": 2},
            "recent_mood": "FRUSTRATED",
        }

        biases = detect_biases(
            sentiment_score=-0.2,
            behaviour_profile=behaviour_profile,
            prompt=prompt_text,
            memory_overview=memory_overview,
            behaviour_insights=behaviour_insights,
        )
        output["bias_flags"] = _pretty_biases(biases)

        score = compute_psychology_score(
            sentiment_score=-0.2,
            behaviour_profile=behaviour_profile,
            bias_flags=biases,
        )
        output["psychology_score"] = score.as_dict()

        conditioning = generate_conditioning_plan(
            score=score,
            bias_flags=biases,
            sentiment_label="NEGATIVE",
        )
        output["conditioning_plan"] = conditioning

    print("=== Market Intelligence (mock) ===")
    print(json.dumps(output["market_intelligence"], indent=2))
    print("\n=== Psychology Artifacts (mock) ===")
    print(json.dumps(
        {
            "bias_flags": output["bias_flags"],
            "psychology_score": output["psychology_score"],
            "conditioning_plan": output["conditioning_plan"],
        },
        indent=2,
    ))

    return output


if __name__ == "__main__":
    run_demo()
