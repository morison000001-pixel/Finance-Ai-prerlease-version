"""Generate financial psychology recommendations based on score and biases."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Optional

from .bias import BiasFlag
from .score import PsychologyScore


@dataclass(slots=True)
class Recommendation:
    type: str
    title: str
    message: str
    cooldown_minutes: Optional[int] = None

    def as_dict(self) -> dict:
        payload = {
            "type": self.type,
            "title": self.title,
            "message": self.message,
        }
        if self.cooldown_minutes is not None:
            payload["cooldown_minutes"] = self.cooldown_minutes
        return payload


def generate_recommendations(
    *,
    score: PsychologyScore,
    bias_flags: Iterable[BiasFlag],
    behaviour_profile: Optional[dict],
) -> List[Recommendation]:
    """Return actionable suggestions derived from current psychology signals."""

    recommendations: List[Recommendation] = []
    profile = behaviour_profile or {}
    execution_ratio = 0.0
    prompts_total = profile.get("prompts_total", 0) or 0
    executions_total = profile.get("executions_total", 0) or 0

    if prompts_total:
        execution_ratio = executions_total / max(float(prompts_total), 1.0)

    bias_lookup = {flag.bias.upper(): flag for flag in bias_flags}

    if score.level == "CRITICAL":
        recommendations.append(
            Recommendation(
                type="COOLDOWN",
                title="Immediate cool-down advised",
                message="Psychology score is critical. Pause new trades and focus on recovery rituals.",
                cooldown_minutes=90,
            )
        )

    if "EMOTIONAL_DISTRESS" in bias_lookup or "REVENGE_TRADING" in bias_lookup:
        recommendations.append(
            Recommendation(
                type="COOLDOWN",
                title="Step away before trading",
                message="Negative sentiment coupled with recent setbacks detected. Take at least an hour away from markets.",
                cooldown_minutes=60,
            )
        )

    if "OVERTRADING" in bias_lookup or execution_ratio >= 0.9:
        recommendations.append(
            Recommendation(
                type="BEHAVIOUR_NUDGE",
                title="Dial back execution cadence",
                message="Execution ratio is very high. Review your playbook and only act on premium setups today.",
            )
        )

    if "EUPHORIA" in bias_lookup:
        recommendations.append(
            Recommendation(
                type="RISK_CHECK",
                title="Revisit risk controls",
                message="Strong positive sentiment detected. Re-affirm stop losses and position sizing before placing trades.",
            )
        )

    if score.level == "CAUTION" and not recommendations:
        recommendations.append(
            Recommendation(
                type="REFLECTION",
                title="Log a quick journal entry",
                message="Score is in caution zone. Capture what’s working and what feels off before continuing.",
            )
        )

    return recommendations
