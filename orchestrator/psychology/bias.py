"""Rule-based bias detector for behavioural insights (Phase 8)."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Optional


@dataclass(slots=True)
class BiasFlag:
    bias: str
    severity: str
    rationale: str
_SEVERITY_RANK: Dict[str, int] = {"LOW": 0, "MEDIUM": 1, "HIGH": 2}


def _register_flag(flags: Dict[str, BiasFlag], *, name: str, severity: str, rationale: str) -> None:
    severity = severity.upper()
    current = flags.get(name)
    if current is None or _SEVERITY_RANK.get(severity, 0) > _SEVERITY_RANK.get(current.severity, 0):
        flags[name] = BiasFlag(bias=name, severity=severity, rationale=rationale)


def detect_biases(
    *,
    sentiment_score: float,
    behaviour_profile: Optional[dict],
    prompt: Optional[str] = None,
    memory_overview: Optional[dict] = None,
    behaviour_insights: Optional[dict] = None,
) -> List[BiasFlag]:
    """Return heuristic behavioural bias flags with Phase 8 enhancements."""

    flags: Dict[str, BiasFlag] = {}
    profile = behaviour_profile or {}

    prompts_total = profile.get("prompts_total", 0) or 0
    executions_total = profile.get("executions_total", 0) or 0
    executions_failed = profile.get("executions_failed", 0) or 0

    execution_ratio = 0.0
    failure_rate = 0.0
    if prompts_total:
        execution_ratio = executions_total / max(float(prompts_total), 1.0)
    if executions_total:
        failure_rate = executions_failed / max(float(executions_total), 1.0)

    insights_metrics = (behaviour_insights or {}).get("metrics") or {}
    if insights_metrics.get("execution_rate") is not None:
        execution_ratio = float(insights_metrics["execution_rate"])
    if insights_metrics.get("failure_rate") is not None:
        failure_rate = float(insights_metrics["failure_rate"])

    prompt_text = (prompt or "").lower()
    mood_histogram = (memory_overview or {}).get("mood_histogram") or {}
    recent_mood = (memory_overview or {}).get("recent_mood")

    if prompts_total >= 5 and execution_ratio > 0.9:
        _register_flag(
            flags,
            name="OVERTRADING",
            severity="HIGH",
            rationale="Execution ratio unusually high; consider cooldown.",
        )

    if execution_ratio >= 0.75 and ("buy now" in prompt_text or "enter now" in prompt_text):
        _register_flag(
            flags,
            name="IMPULSE_TRADING",
            severity="MEDIUM",
            rationale="High execution momentum and intent wording suggest impulse entries.",
        )

    if executions_failed >= 3 or failure_rate >= 0.35:
        _register_flag(
            flags,
            name="LOSS_AVERSION",
            severity="MEDIUM",
            rationale="Multiple failed executions recorded recently.",
        )

    if sentiment_score >= 0.35 and executions_total > 0 and executions_failed == 0:
        _register_flag(
            flags,
            name="OVERCONFIDENCE",
            severity="MEDIUM",
            rationale="Positive sentiment with flawless record—monitor risk discipline.",
        )

    if sentiment_score <= -0.35 and executions_total > 0 and executions_failed > 0:
        _register_flag(
            flags,
            name="REVENGE_TRADING",
            severity="MEDIUM",
            rationale="Negative sentiment combined with recent failures.",
        )

    if sentiment_score <= -0.33 or (recent_mood and str(recent_mood).upper() in {"FRUSTRATED", "STRESSED"}):
        _register_flag(
            flags,
            name="EMOTIONAL_DISTRESS",
            severity="HIGH",
            rationale="Sustained negative sentiment or mood suggests elevated stress.",
        )

    if sentiment_score >= 0.5:
        _register_flag(
            flags,
            name="EUPHORIA",
            severity="MEDIUM",
            rationale="Highly positive sentiment—watch for risk complacency.",
        )

    fomo_keywords = ("miss", "missed", "opportunity", "chance")
    contains_fomo_word = any(keyword in prompt_text for keyword in fomo_keywords)
    if sentiment_score >= 0.25 and execution_ratio >= 0.6 and contains_fomo_word:
        _register_flag(
            flags,
            name="FOMO",
            severity="HIGH" if execution_ratio >= 0.85 else "MEDIUM",
            rationale="Language indicates fear of missing out alongside high participation.",
        )

    if failure_rate >= 0.4 and sentiment_score <= -0.2 and not contains_fomo_word:
        _register_flag(
            flags,
            name="CAPITULATION",
            severity="LOW" if failure_rate < 0.55 else "MEDIUM",
            rationale="Elevated failure rate with negative sentiment—pause to reassess playbook.",
        )

    # Anchoring: repeated numeric focus or references to fixed prices.
    if re.search(r"(price|قیمت)\s*(at|=)?\s*\d", prompt_text):
        _register_flag(
            flags,
            name="ANCHORING",
            severity="LOW" if abs(sentiment_score) < 0.3 else "MEDIUM",
            rationale="Prompt emphasises fixed price levels—watch for anchoring bias.",
        )

    if mood_histogram:
        total_moods = sum(int(count) for count in mood_histogram.values())
        stressed = int(mood_histogram.get("FRUSTRATED", 0)) + int(mood_histogram.get("STRESSED", 0))
        if total_moods > 0 and stressed / total_moods >= 0.5:
            _register_flag(
                flags,
                name="STRESS_PATTERN",
                severity="HIGH",
                rationale="Conversation memory shows sustained stressed or frustrated moods.",
            )

    return list(flags.values())