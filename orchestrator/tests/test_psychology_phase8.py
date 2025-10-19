from orchestrator.psychology.bias import detect_biases
from orchestrator.psychology.conditioning import generate_conditioning_plan
from orchestrator.psychology.score import PsychologyScore


def test_detect_biases_flags_fomo_and_overtrading():
    behaviour_profile = {
        "prompts_total": 12,
        "executions_total": 11,
        "executions_failed": 1,
    }
    prompt = "I missed the last breakout and do not want to miss another chance. Buy now?"

    flags = detect_biases(
        sentiment_score=0.4,
        behaviour_profile=behaviour_profile,
        prompt=prompt,
        behaviour_insights={"metrics": {"execution_rate": 0.92}},
    )
    labels = {flag.bias for flag in flags}

    assert "OVERTRADING" in labels
    assert "FOMO" in labels


def test_detect_biases_uses_memory_overview_for_stress():
    flags = detect_biases(
        sentiment_score=-0.1,
        behaviour_profile={"prompts_total": 3, "executions_total": 1, "executions_failed": 1},
        prompt="Holding positions because price at 150",
        memory_overview={"recent_mood": "FRUSTRATED", "mood_histogram": {"FRUSTRATED": 6, "BALANCED": 2}},
    )
    labels = {flag.bias for flag in flags}

    assert "STRESS_PATTERN" in labels
    assert "ANCHORING" in labels


def test_generate_conditioning_plan_returns_exercises_and_cooldown():
    score = PsychologyScore(score=35, level="CRITICAL", factors=["Test"])
    bias_flags = detect_biases(
        sentiment_score=-0.4,
        behaviour_profile={"prompts_total": 6, "executions_total": 6, "executions_failed": 3},
        prompt="I missed the move and need to get back now",
    )

    plan = generate_conditioning_plan(
        score=score,
        bias_flags=bias_flags,
        sentiment_label="NEGATIVE",
        existing_cooldown_minutes=None,
    )

    assert plan["exercises"], "Expected at least one conditioning exercise"
    assert plan.get("cooldown"), "Critical score should trigger cooldown"
    assert plan["cooldown"]["minutes"] >= 45
