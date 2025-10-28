from pathlib import Path
from types import SimpleNamespace

import pytest

from ml.insights import (
    FeatureAnalysisRepository,
    get_explainability_engine,
    get_indicator_combination_recommender,
    get_meta_evaluator,
    reset_insight_singletons,
)


class DummyIndicator:
    def __init__(self, identifier: str, metadata=None):
        self.id = identifier
        self.metadata = metadata or {}


@pytest.fixture(autouse=True)
def _reset_singletons(monkeypatch, tmp_path):
    analysis_path = tmp_path / "feature_analysis.json"
    training_path = tmp_path / "training_report.json"

    sample_dir = Path(__file__).resolve().parent / "data"
    analysis_path.write_text((sample_dir / "sample_feature_analysis.json").read_text(encoding="utf-8"), encoding="utf-8")
    training_path.write_text((sample_dir / "sample_training_report.json").read_text(encoding="utf-8"), encoding="utf-8")

    monkeypatch.setenv("AI_FEATURE_ANALYSIS_PATH", str(analysis_path))
    monkeypatch.setenv("AI_TRAINING_REPORT_PATH", str(training_path))
    reset_insight_singletons()
    yield
    reset_insight_singletons()


def test_indicator_combination_recommender_orders_by_score():
    recommender = get_indicator_combination_recommender()
    combos = recommender.recommend(symbol="SOLUSDT", timeframe="1m", top_n=2)
    assert combos, "expected at least one combination"
    assert combos[0].features == ("ema_fast", "rsi")
    assert combos[0].score >= combos[-1].score


def test_meta_evaluator_returns_score():
    blueprint = SimpleNamespace(indicators=[DummyIndicator("ema"), DummyIndicator("rsi")])
    recommender = get_indicator_combination_recommender()
    combos = recommender.recommend(symbol="SOLUSDT", timeframe="1m", top_n=3)

    meta = get_meta_evaluator().evaluate(blueprint, combos)
    assert meta is not None
    assert 0.0 <= meta["score"] <= 1.0
    assert meta["best_combination"]["features"] == ["ema_fast", "rsi"]


def test_explainability_engine_plan_explanations():
    blueprint = SimpleNamespace(indicators=[DummyIndicator("ema"), DummyIndicator("rsi")])
    recommender = get_indicator_combination_recommender()
    combos = recommender.recommend(symbol="SOLUSDT", timeframe="1m", top_n=3)

    explanations = get_explainability_engine().plan_explanations(blueprint, combos)
    top_features = explanations["top_features"]
    assert any(item["feature"] == "ema_fast" for item in top_features)
    assert explanations["combinations"][0]["features"] == ["ema_fast", "rsi"]


def test_signal_explanations_include_thresholds():
    explanations = get_explainability_engine().signal_explanations(top_n=3)
    assert "feature_rank" in explanations
    assert explanations["thresholds"]["logistic_default"] == pytest.approx(0.5)


def test_training_metrics_exposed():
    repository = FeatureAnalysisRepository.from_env()
    metrics = repository.training_metrics()
    assert metrics["flags"] == ["accuracy_unavailable"]
    report = metrics["classification_report"]
    assert report["1"]["recall"] == pytest.approx(0.65)
