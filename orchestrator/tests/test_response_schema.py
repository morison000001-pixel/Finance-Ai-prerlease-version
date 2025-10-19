import datetime
from types import SimpleNamespace
from unittest.mock import patch

from orchestrator.intent_router import IntentResult
from orchestrator.plan_builder import Plan
from orchestrator.response_schema import build_response_envelope


def _make_backtest_plan() -> Plan:
    job = {
        "job_id": "job-1",
        "type": "Backtest",
        "runner": "java-ta4j",
        "payload": {},
    }
    return Plan(plan_id="plan-1", jobs=[job], post_processors=[])


def _make_intent() -> IntentResult:
    return IntentResult(intent="Backtest", confidence=0.9, entities={}, prompt="test")


def test_build_response_envelope_attaches_dashboard_analytics():
    plan = _make_backtest_plan()
    intent = _make_intent()
    execution = {
        "status": "SUCCEEDED",
        "jobs": [
            {
                "job_id": "job-1",
                "runner": "java-ta4j",
                "type": "Backtest",
                "status": "SUCCEEDED",
            }
        ],
        "metrics": {"jobs_total": 1},
        "post_processors": [],
    }

    fake_dataset = SimpleNamespace(
        dataset_id="demo-dataset",
        as_artifact=lambda: {
            "dataset_id": "demo-dataset",
            "links": {},
            "last_modified": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        },
    )

    indicator_payload = {
        "dataset_id": "demo-dataset",
        "count": 2,
        "indicators": [
            {"id": "rsi", "label": "RSI", "win_rate": 0.6},
            {"id": "macd", "label": "MACD", "win_rate": 0.55},
        ],
    }

    summary_payload = {
        "bars": 1000,
        "entries": 25,
        "win_rate": 0.61,
    }

    with (
        patch("orchestrator.response_schema.get_facade_base_url", return_value="https://example.com"),
        patch("orchestrator.response_schema.fetch_latest_dataset", return_value=fake_dataset),
        patch("orchestrator.response_schema.fetch_indicator_leaderboard", return_value=indicator_payload),
        patch("orchestrator.response_schema.fetch_dataset_summary", return_value=summary_payload),
    ):
        envelope = build_response_envelope(
            prompt="backtest SOL",
            user_id="user-1",
            intent=intent,
            plan=plan,
            execution=execution,
            started_at=datetime.datetime.now(datetime.timezone.utc),
            finished_at=datetime.datetime.now(datetime.timezone.utc),
        )

    dashboards = envelope["artifacts"].get("dashboards", [])
    assert dashboards, "Expected dashboard artifacts to be attached"
    analytics = dashboards[0].get("analytics")
    assert analytics is not None
    assert analytics["summary"] == summary_payload
    assert analytics["indicator_leaderboard"] == indicator_payload


def test_build_response_envelope_gracefully_handles_missing_analytics():
    plan = _make_backtest_plan()
    intent = _make_intent()

    with (
        patch("orchestrator.response_schema.get_facade_base_url", return_value="https://example.com"),
        patch("orchestrator.response_schema.fetch_latest_dataset", return_value=None),
    ):
        envelope = build_response_envelope(
            prompt="backtest SOL",
            user_id="user-1",
            intent=intent,
            plan=plan,
            execution=None,
        )

    dashboards = envelope["artifacts"].get("dashboards", [])
    assert dashboards == []


def test_build_response_envelope_includes_plan_insights():
    plan = Plan(
        plan_id="plan-2",
        jobs=[
            {
                "job_id": "job-2",
                "type": "Backtest",
                "runner": "java-ta4j",
                "payload": {
                    "strategy": {
                        "metadata": {
                            "indicator_combinations": [
                                {"features": ["ema_fast", "rsi"], "score": 0.74}
                            ],
                            "meta_evaluation": {"score": 0.81, "coverage_ratio": 0.6},
                            "explanations": {
                                "top_features": [
                                    {"feature": "ema_fast", "importance": 0.3, "selected": True}
                                ]
                            },
                        }
                    }
                },
            }
        ],
        post_processors=[],
    )
    intent = _make_intent()

    envelope = build_response_envelope(
        prompt="backtest SOL",
        user_id="user-1",
        intent=intent,
        plan=plan,
        execution=None,
    )

    insights = envelope.get("insights")
    assert insights is not None
    assert insights["indicator_combinations"][0]["features"] == ["ema_fast", "rsi"]
    assert insights["meta_evaluation"]["score"] == 0.81
    assert insights["explanations"]["top_features"][0]["feature"] == "ema_fast"
