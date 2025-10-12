"""Composite financial psychology scoring helpers."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Optional

from .bias import BiasFlag


@dataclass(slots=True)
class PsychologyScore:
    score: int  # 0..100
    level: str  # STABLE, CAUTION, CRITICAL
    factors: List[str]

    def as_dict(self) -> dict:
        return {
            "score": self.score,
            "level": self.level,
            "factors": list(self.factors),
        }


def _clamp(value: float, minimum: float = 0.0, maximum: float = 100.0) -> float:
    return max(minimum, min(maximum, value))


def compute_psychology_score(
    *,
    sentiment_score: float,
    behaviour_profile: Optional[dict],
    bias_flags: Iterable[BiasFlag],
) -> PsychologyScore:
    """Return a lightweight 0-100 psychology score with qualitative level."""

    score = 50.0
    factors: List[str] = []

    if sentiment_score:
        sentiment_adjust = sentiment_score * 30.0
        score += sentiment_adjust
        if sentiment_adjust >= 5:
            factors.append("Positive sentiment buoying confidence")
        elif sentiment_adjust <= -5:
            factors.append("Negative sentiment dragging outlook")

    profile = behaviour_profile or {}
    prompts_total = profile.get("prompts_total", 0) or 0
    executions_total = profile.get("executions_total", 0) or 0
    executions_failed = profile.get("executions_failed", 0) or 0

    if prompts_total:
        execution_ratio = executions_total / max(float(prompts_total), 1.0)
        if execution_ratio > 0.85:
            penalty = (execution_ratio - 0.85) * 60.0
            score -= penalty
            factors.append("High follow-through rate suggests potential overtrading")
        elif execution_ratio < 0.35:
            boost = (0.35 - execution_ratio) * 30.0
            score += boost
            factors.append("Low execution ratio implies caution")

    if executions_total:
        failure_rate = executions_failed / max(float(executions_total), 1.0)
        if failure_rate >= 0.2:
            penalty = failure_rate * 70.0
            score -= penalty
            factors.append("Recent execution failures weighing on confidence")
        elif failure_rate <= 0.05 and executions_total >= 5:
            bonus = (0.05 - failure_rate) * 40.0
            score += bonus
            factors.append("Consistent execution success supporting stability")

    severity_penalty = {"LOW": 5.0, "MEDIUM": 10.0, "HIGH": 15.0}
    active_biases = list(bias_flags)
    for flag in active_biases:
        penalty = severity_penalty.get(flag.severity.upper(), 10.0)
        score -= penalty
        factors.append(f"Bias detected: {flag.bias.title().replace('_', ' ')}")

    score = _clamp(score)

    if score >= 70:
        level = "STABLE"
    elif score >= 40:
        level = "CAUTION"
    else:
        level = "CRITICAL"

    return PsychologyScore(score=int(round(score)), level=level, factors=factors)
