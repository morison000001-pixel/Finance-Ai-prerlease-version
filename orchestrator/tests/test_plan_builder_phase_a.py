import json
from pathlib import Path

import pytest

from orchestrator.intent_router import IntentResult
from orchestrator.plan_builder import build_plan
from ml.insights import reset_insight_singletons
from orchestrator.ml_filter import reset_ml_filter_cache


@pytest.fixture(autouse=True)
def configure_phase_a_artifacts(monkeypatch, tmp_path):
    root = Path(__file__).resolve().parents[2]
    data_dir = root / "ml" / "tests" / "data"
    monkeypatch.setenv("AI_FEATURE_ANALYSIS_PATH", str(data_dir / "sample_feature_analysis.json"))
    monkeypatch.setenv("AI_TRAINING_REPORT_PATH", str(data_dir / "sample_training_report.json"))
    sample_model = {
        "learner": {
            "attributes": {"base_score": "0.5"},
            "gradient_booster": {
                "model": {
                    "trees": [
                        {
                            "tree_structure": {
                                "nodeid": 0,
                                "split": "f0",
                                "split_condition": 0.42,
                                "yes": 1,
                                "no": 2,
                                "missing": 1,
                                "children": [
                                    {"nodeid": 1, "leaf": 0.3},
                                    {"nodeid": 2, "leaf": -0.2},
                                ],
                            }
                        }
                    ]
                }
            },
        }
    }
    model_path = tmp_path / "sample_model.json"
    model_path.write_text(json.dumps(sample_model), encoding="utf-8")
    monkeypatch.setenv("AI_ML_MODEL_PATH", str(model_path))
    monkeypatch.setenv("AI_ML_FILTER_THRESHOLD", "0.6")
    reset_ml_filter_cache()
    reset_insight_singletons()
    yield
    reset_ml_filter_cache()
    reset_insight_singletons()


def _intent_result() -> IntentResult:
    return IntentResult(
        intent="Backtest",
        confidence=0.9,
        entities={
            "symbol": "SOLUSDT",
            "timeframe": "1m",
            "lookback": "30d",
            "strategy": "ema",
        },
        clarifications=[],
        prompt="Run an EMA backtest on SOLUSDT for 30 days at 1m",
    )


def test_plan_builder_attaches_indicator_combinations():
    plan = build_plan(_intent_result(), user_id="demo")
    assert plan.jobs
    payload = plan.jobs[0]["payload"]
    metadata = payload["strategy"]["metadata"]

    combinations = metadata.get("indicator_combinations")
    assert combinations
    assert combinations[0]["features"] == ["ema_fast", "rsi"]


def test_plan_builder_includes_meta_evaluation():
    plan = build_plan(_intent_result(), user_id="demo")
    metadata = plan.jobs[0]["payload"]["strategy"]["metadata"]
    meta = metadata.get("meta_evaluation")
    assert meta is not None
    assert 0.0 <= meta["score"] <= 1.0
    assert meta["best_combination"]["features"] == ["ema_fast", "rsi"]


def test_plan_builder_embeds_explanations():
    plan = build_plan(_intent_result(), user_id="demo")
    metadata = plan.jobs[0]["payload"]["strategy"]["metadata"]
    explanations = metadata.get("explanations")
    assert explanations is not None
    assert any(item["selected"] for item in explanations["top_features"])
    assert explanations["combinations"][0]["features"] == ["ema_fast", "rsi"]


def test_plan_builder_includes_ml_filter_metadata():
    plan = build_plan(_intent_result(), user_id="demo")
    payload = plan.jobs[0]["payload"]
    metadata = payload["strategy"]["metadata"]
    ml_filter_meta = metadata.get("ml_filter")
    assert ml_filter_meta is not None
    assert ml_filter_meta["ready"] is True
    assert ml_filter_meta["model"]["feature_count"] >= 1
    assert payload["ml_filter"]["threshold"] == pytest.approx(0.6)
