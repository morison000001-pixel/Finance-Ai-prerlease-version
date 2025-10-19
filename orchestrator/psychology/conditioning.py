"""Mental conditioning plan generator for Phase 8 psychology intelligence."""
from __future__ import annotations

from typing import Dict, Iterable, List, Optional

from .bias import BiasFlag
from .score import PsychologyScore


_EXERCISE_LIBRARY: Dict[str, Dict[str, str]] = {
    "EMOTIONAL_DISTRESS": {
        "title": "Box breathing reset",
        "focus": "respiration",
        "notes": "Inhale for four counts, hold for four, exhale for four. Repeat for five minutes before analysing charts.",
    },
    "REVENGE_TRADING": {
        "title": "Loss review journal",
        "focus": "reflection",
        "notes": "Write down the trigger, emotion, and lesson from the last loss to break the retaliation loop.",
    },
    "OVERTRADING": {
        "title": "Trade gating checklist",
        "focus": "discipline",
        "notes": "List three prerequisites (setup quality, risk, market context) and tick them before any new position.",
    },
    "FOMO": {
        "title": "Opportunity filter",
        "focus": "selectivity",
        "notes": "Score the setup on conviction, liquidity, and risk-to-reward. Enter only if all scores exceed 7/10.",
    },
    "LOSS_AVERSION": {
        "title": "Stop-loss rehearsal",
        "focus": "risk management",
        "notes": "Simulate exiting three prior trades exactly at the planned stop to reinforce disciplined exits.",
    },
    "ANCHORING": {
        "title": "Scenario reframe",
        "focus": "cognitive flexibility",
        "notes": "Sketch two alternate scenarios where the anchored price fails. Define responses for both paths.",
    },
    "STRESS_PATTERN": {
        "title": "Micro-break cadence",
        "focus": "recovery",
        "notes": "Schedule a 5-minute break every 45 minutes of screen time to decompress and reset focus.",
    },
}


def _normalise_bias_key(flag: BiasFlag) -> str:
    return flag.bias.upper()


def _build_exercise(flag: BiasFlag) -> Optional[Dict[str, object]]:
    library_entry = _EXERCISE_LIBRARY.get(_normalise_bias_key(flag))
    if not library_entry:
        return None
    exercise = {
        "title": library_entry["title"],
        "focus": library_entry["focus"],
        "duration_minutes": 5 if flag.severity == "LOW" else 10,
        "notes": library_entry["notes"],
        "trigger": flag.bias,
        "severity": flag.severity,
    }
    return exercise


def generate_conditioning_plan(
    *,
    score: PsychologyScore,
    bias_flags: Iterable[BiasFlag],
    sentiment_label: str,
    existing_cooldown_minutes: Optional[int] = None,
) -> Dict[str, object]:
    """Return a mental conditioning plan derived from current psychology signals."""

    plan: Dict[str, object] = {"exercises": []}
    exercises: List[Dict[str, object]] = []

    bias_list = list(bias_flags)
    for flag in bias_list:
        exercise = _build_exercise(flag)
        if exercise:
            exercises.append(exercise)

    if score.level == "CAUTION" and not exercises:
        exercises.append(
            {
                "title": "Five-minute sentiment check",
                "focus": "awareness",
                "duration_minutes": 5,
                "notes": "Rate your current mood, define a single objective for the session, and log it before trading.",
                "trigger": "PSYCHOLOGY_SCORE",
                "severity": score.level,
            }
        )

    if score.level == "CRITICAL" or any(flag.severity == "HIGH" for flag in bias_list):
        exercises.insert(
            0,
            {
                "title": "Cooling breath routine",
                "focus": "grounding",
                "duration_minutes": 8,
                "notes": "Focus on slow exhale-focused breathing to bring heart rate down prior to decisions.",
                "trigger": "STRESS_RESPONSE",
                "severity": "HIGH",
            },
        )

    if exercises:
        plan["exercises"] = exercises

    should_apply_cooldown = (
        (score.level == "CRITICAL")
        or any(flag.bias.upper() in {"EMOTIONAL_DISTRESS", "OVERTRADING", "FOMO", "STRESS_PATTERN"} and flag.severity == "HIGH" for flag in bias_list)
        or sentiment_label.upper() == "NEGATIVE" and any(flag.severity == "HIGH" for flag in bias_list)
    )

    if should_apply_cooldown and not existing_cooldown_minutes:
        plan["cooldown"] = {
            "minutes": 60 if score.level == "CRITICAL" else 45,
            "reason": "Automated mental cooldown based on psychology signals.",
        }

    return plan