from datetime import datetime, timezone

from orchestrator.coach import PersonaConfig
from orchestrator.coach_companion import build_companion_payload
from orchestrator.plan_builder import Plan
from orchestrator.psychology.score import PsychologyScore


def _sample_plan() -> Plan:
    return Plan(
        plan_id="plan-xyz",
        jobs=[{"job_id": "job-1", "type": "Backtest", "runner": "java-ta4j"}],
        post_processors=[],
    )


def test_companion_payload_uses_memory_and_execution_details():
    persona = PersonaConfig(name="strict_mentor", tone="direct", traits=("no_nonsense",))
    psychology = PsychologyScore(score=55, level="CAUTION", factors=[])
    plan = _sample_plan()

    execution = {
        "status": "SUCCEEDED",
        "jobs": [
            {"job_id": "job-1", "status": "SUCCEEDED", "runner": "java-ta4j"},
            {"job_id": "job-2", "status": "FAILED", "runner": "mock"},
        ],
        "metrics": {"jobs_total": 2, "jobs_succeeded": 1},
    }

    behaviour_profile = {"prompts_total": 10, "executions_total": 7, "executions_failed": 2}
    behaviour_insights = {
        "metrics": {
            "prompts_total": 10,
            "executions_total": 7,
            "failure_rate": 2 / 7,
            "execution_rate": 0.7,
        },
        "trends": {
            "samples": 5,
            "score_change": 4.0,
            "score_direction": "UP",
            "sentiment_change": 0.1,
            "sentiment_direction": "FLAT",
        },
        "mistakes": {
            "top_biases": [{"bias": "FOMO", "count": 3}],
        },
    }

    memory_overview = {
        "recent_mood": "FRUSTRATED",
        "mood_histogram": {"FRUSTRATED": 4, "BALANCED": 1},
    }

    fusion_payload = {
        "portfolio_posture": "Conservative",
        "notes": ["Risk-to-reward profile weak (<=1.0), tighten stops or skip trades."],
    }

    follow_up_time = datetime(2025, 10, 20, 9, 0, tzinfo=timezone.utc).isoformat()
    pending_follow_up = {
        "scheduled_at": follow_up_time,
        "template": "coach_daily_check_in",
    }

    payload = build_companion_payload(
        user_id="user-1",
        persona=persona,
        sentiment_score=-0.35,
        sentiment_label="NEGATIVE",
        psychology_score=psychology,
        behaviour_profile=behaviour_profile,
        behaviour_insights=behaviour_insights,
        memory_overview=memory_overview,
        plan=plan,
        execution=execution,
        fusion_payload=fusion_payload,
        pending_follow_up=pending_follow_up,
    )

    assert payload["mood"]["label"] == "FRUSTRATED"
    assert payload["mood"]["confidence"] == 0.8
    assert payload["self_review"]["has_recent_execution"] is True
    assert payload["self_review"]["summary"]["jobs_failed"] == 1
    assert any(tp["kind"] == "signal_alignment" for tp in payload["touchpoints"])
    assert payload["next_follow_up"]["scheduled_at"] == follow_up_time
    assert any("loss" in question.lower() for question in payload["self_review"]["reflection_questions"])


def test_companion_payload_handles_missing_optional_inputs():
    persona = PersonaConfig(name="calm_coach", tone="calm", traits=("empathetic", "patient"))
    psychology = PsychologyScore(score=72, level="STABLE", factors=[])
    plan = _sample_plan()

    payload = build_companion_payload(
        user_id="user-2",
        persona=persona,
        sentiment_score=0.0,
        sentiment_label="NEUTRAL",
        psychology_score=psychology,
        behaviour_profile=None,
        behaviour_insights=None,
        memory_overview=None,
        plan=plan,
        execution=None,
        fusion_payload=None,
        pending_follow_up=None,
    )

    assert payload["mood"]["label"] == "BALANCED"
    assert payload["self_review"]["has_recent_execution"] is False
    assert payload["self_review"]["summary"]["status"] == "NOT_EXECUTED"
    assert any(tp["kind"] == "mood_check" for tp in payload["touchpoints"])
    assert "next_follow_up" not in payload