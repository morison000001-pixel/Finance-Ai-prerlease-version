from datetime import datetime, timezone

import pytest

from orchestrator.plan_builder import Plan
from orchestrator.signal_fusion import attach_signal_fusion, compute_internal_signal_fusion


class _DummyTradeRecord:
    def __init__(self):
        self.dataset_id = "demo-dataset"
        self.source_path = "demo.csv"
        self.symbol = "SOLUSDT"
        self.timeframe = "1h"
        self.run_label = None
        self.trades_total = 120
        self.wins = 70
        self.losses = 50
        self.win_rate = 0.5833
        self.avg_win = 1.8
        self.avg_loss = -1.0
        self.expectancy = 0.42
        self.avg_return_pct = 0.53
        self.net_return_pct = None
        self.hold_minutes_avg = 45.0
        self.ingested_at = datetime.now(tz=timezone.utc)
        self.tags = {}


@pytest.fixture()
def sample_plan():
    return Plan(
        plan_id="plan-123",
        jobs=[
            {
                "job_id": "job-1",
                "type": "Backtest",
                "runner": "java-ta4j",
                "payload": {
                    "symbol": "SOLUSDT",
                    "timeframe": "1h",
                    "strategy": {
                        "metadata": {
                            "meta_evaluation": {"score": 0.72},
                            "indicator_combinations": [
                                {"features": ["ema", "rsi"], "score": 0.68}
                            ],
                        }
                    },
                },
            }
        ],
        post_processors=[],
    )


@pytest.fixture()
def sample_envelope():
    return {
        "metadata": {
            "market_pulse": {
                "pulse": 62,
                "components": {"user_flow": 0.55},
            }
        },
        "artifacts": {
            "psychology": {"score_card": {"score": 64, "level": "CAUTION"}},
            "behaviour": {
                "insights": {
                    "metrics": {
                        "execution_rate": 0.48,
                        "failure_rate": 0.12,
                    }
                }
            },
        },
    }


def test_signal_fusion_compiles_metrics(monkeypatch, sample_plan, sample_envelope):
    record = _DummyTradeRecord()
    monkeypatch.setattr(
        "orchestrator.signal_fusion.list_trade_metrics",
        lambda *args, **kwargs: [record],
    )

    fusion = compute_internal_signal_fusion(plan=sample_plan, envelope=sample_envelope)

    assert fusion["composite_score"] > 0
    assert fusion["portfolio_posture"] in {"Conservative", "Balanced", "Aggressive"}
    assert fusion["risk_to_reward"]["ratio"] == pytest.approx(1.8)
    assert fusion["components"], "expected component payloads"
    assert any("Risk-to-reward" in note for note in fusion["notes"])

    attach_signal_fusion(envelope=sample_envelope, plan=sample_plan)
    fusion_artifacts = sample_envelope["artifacts"].get("fusion", {})
    assert "internal_signal" in fusion_artifacts
    assert sample_envelope["metadata"]["fusion"]["portfolio_posture"] == fusion["portfolio_posture"]


def test_signal_fusion_handles_missing_data(monkeypatch):
    envelope = {"metadata": {}, "artifacts": {}}
    monkeypatch.setattr(
        "orchestrator.signal_fusion.list_trade_metrics",
        lambda *args, **kwargs: [],
    )

    minimal_plan = Plan(plan_id="plan-min", jobs=[], post_processors=[])
    fusion = compute_internal_signal_fusion(plan=minimal_plan, envelope=envelope)

    assert fusion["composite_score"] == pytest.approx(50.0)
    assert fusion["portfolio_posture"] == "Balanced"
    assert fusion["risk_to_reward"] is None
