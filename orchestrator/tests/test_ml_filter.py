import json
from pathlib import Path

import pytest

from orchestrator.ml_filter import build_ml_filter_summary, reset_ml_filter_cache
from ml.insights import reset_insight_singletons


@pytest.fixture(autouse=True)
def configure_ml_filter_environment(monkeypatch, tmp_path):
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
                                "split": "f1",
                                "split_condition": 0.37,
                                "yes": 1,
                                "no": 2,
                                "missing": 1,
                                "children": [
                                    {"nodeid": 1, "leaf": 0.22},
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


def test_build_ml_filter_summary_parses_metadata():
    summary = build_ml_filter_summary()
    assert summary["ready"] is True
    model = summary["model"]
    assert model["exists"] is True
    assert model["trees"] == 1
    assert model["feature_count"] >= 1
    metrics = summary["training_metrics"]
    assert metrics["flags"] == ["accuracy_unavailable"]


def test_ml_filter_summary_handles_missing_model(monkeypatch, tmp_path):
    missing_path = tmp_path / "missing_model.json"
    monkeypatch.setenv("AI_ML_MODEL_PATH", str(missing_path))
    reset_ml_filter_cache()
    summary = build_ml_filter_summary()
    assert summary["ready"] is False
    assert summary["model"]["exists"] is False
    assert Path(summary["model"]["path"]) == missing_path
