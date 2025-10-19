"""Phase 7 companion utilities for coach personas, mood loops, and self-review."""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Dict, List, Optional

from .coach import PersonaConfig
from .plan_builder import Plan
from .psychology.score import PsychologyScore


_MOOD_MESSAGES: Dict[str, str] = {
    "BALANCED": "Keeping things steady today. Want to review the plan together?",
    "CAUTIOUS": "Caution is good. Let's double-check the risk before you act.",
    "STRESSED": "Stress detected. Take a breath and walk me through what feels risky.",
    "FRUSTRATED": "Frustration spikes accuracy risk. Let's slow the pace and reset.",
    "UPBEAT": "Momentum is on your side. Keep discipline tight and note stop levels.",
    "NEUTRAL": "Quick pulse check: what is the top priority for this session?",
}


def _fallback_mood(psychology_level: Optional[str], sentiment_score: Optional[float]) -> str:
    level = (psychology_level or "").upper()
    if level == "STABLE":
        return "BALANCED"
    if level == "CAUTION":
        return "CAUTIOUS"
    if level == "CRITICAL":
        return "STRESSED"

    if sentiment_score is not None:
        if sentiment_score >= 0.25:
            return "UPBEAT"
        if sentiment_score <= -0.25:
            return "FRUSTRATED"

    return "NEUTRAL"


def _derive_mood_label(memory_overview: Optional[Dict[str, Any]], psychology_level: Optional[str], sentiment_score: Optional[float]) -> str:
    if memory_overview and memory_overview.get("recent_mood"):
        return str(memory_overview["recent_mood"]).upper()
    return _fallback_mood(psychology_level, sentiment_score)


def _compute_mood_confidence(memory_overview: Optional[Dict[str, Any]], label: str) -> Optional[float]:
    if not memory_overview:
        return None
    histogram = memory_overview.get("mood_histogram")
    if not isinstance(histogram, dict) or not histogram:
        return None
    total = sum(int(count) for count in histogram.values())
    if total <= 0:
        return None
    label_count = int(histogram.get(label, 0))
    return round(label_count / total, 2)


def _summarise_trend(behaviour_insights: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    trends = (behaviour_insights or {}).get("trends") or {}
    return {
        "samples": trends.get("samples"),
        "score_change": trends.get("score_change"),
        "score_direction": trends.get("score_direction"),
        "sentiment_change": trends.get("sentiment_change"),
        "sentiment_direction": trends.get("sentiment_direction"),
    }


def _extract_execution_summary(plan: Plan, execution: Optional[Dict[str, Any]]) -> tuple[Dict[str, Any], bool]:
    if not execution:
        return {
            "plan_id": plan.plan_id,
            "status": "NOT_EXECUTED",
            "jobs_total": 0,
            "jobs_succeeded": 0,
            "jobs_failed": 0,
        }, False

    jobs = [job for job in execution.get("jobs", []) if isinstance(job, dict)]
    total = len(jobs)
    succeeded = sum(1 for job in jobs if str(job.get("status", "")).upper() in {"SUCCEEDED", "COMPLETED"})
    failed = sum(1 for job in jobs if str(job.get("status", "")).upper() in {"FAILED", "ERROR"})

    summary = {
        "plan_id": plan.plan_id,
        "status": execution.get("status", "UNKNOWN"),
        "jobs_total": total,
        "jobs_succeeded": succeeded,
        "jobs_failed": failed,
    }

    metrics = execution.get("metrics")
    if isinstance(metrics, dict):
        summary["metrics"] = {k: v for k, v in metrics.items() if isinstance(k, str)}

    last_job = jobs[-1] if jobs else None
    if last_job:
        summary["last_job"] = {
            "job_id": last_job.get("job_id"),
            "status": last_job.get("status"),
            "runner": last_job.get("runner"),
        }

    return summary, total > 0


def _build_reflection_questions(behaviour_insights: Optional[Dict[str, Any]], execution_summary: Dict[str, Any]) -> List[str]:
    questions: List[str] = [
        "What signal or data triggered your last action?",
        "Did you follow the position sizing and stop plan exactly?",
    ]

    metrics = (behaviour_insights or {}).get("metrics") or {}
    failure_rate = metrics.get("failure_rate")
    execution_rate = metrics.get("execution_rate")

    if isinstance(failure_rate, (int, float)) and failure_rate >= 0.2:
        questions.append("Review the last loss: was it driven by plan drift or market noise?")
    if isinstance(execution_rate, (int, float)) and execution_rate >= 0.8:
        questions.append("Execution frequency is high; which trades were truly A-grade setups?")

    mistakes = (behaviour_insights or {}).get("mistakes") or {}
    top_biases = mistakes.get("top_biases")
    if isinstance(top_biases, list) and top_biases:
        bias_names = [entry.get("bias") for entry in top_biases if isinstance(entry, dict) and entry.get("bias")]
        if bias_names:
            joined = ", ".join(bias_names[:2])
            questions.append(f"How did you guard against {joined} creeping into decisions this week?")

    if execution_summary.get("jobs_failed"):
        questions.append("List a corrective step you will apply before the next execution.")

    return questions


def _build_touchpoints(
    *,
    persona: PersonaConfig,
    mood_label: str,
    behaviour_insights: Optional[Dict[str, Any]],
    fusion_payload: Optional[Dict[str, Any]],
    pending_follow_up: Optional[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    touchpoints: List[Dict[str, Any]] = []

    base_message = _MOOD_MESSAGES.get(mood_label, _MOOD_MESSAGES["NEUTRAL"])
    touchpoints.append(
        {
            "kind": "mood_check",
            "persona": persona.name,
            "message": base_message,
            "mood": mood_label,
        }
    )

    metrics = (behaviour_insights or {}).get("metrics") or {}
    if metrics.get("execution_rate") is not None:
        rate = metrics["execution_rate"]
        touchpoints.append(
            {
                "kind": "habit_loop",
                "focus": "execution_rate",
                "value": round(float(rate), 3),
                "message": "Track execution cadence versus conviction to avoid autopilot trades.",
            }
        )
    if metrics.get("failure_rate") is not None:
        failure = metrics["failure_rate"]
        touchpoints.append(
            {
                "kind": "habit_loop",
                "focus": "failure_rate",
                "value": round(float(failure), 3),
                "message": "Review stop placement discipline before triggering the next order.",
            }
        )

    if fusion_payload:
        posture = fusion_payload.get("portfolio_posture")
        notes = fusion_payload.get("notes")
        touchpoints.append(
            {
                "kind": "signal_alignment",
                "posture": posture,
                "summary": notes[0] if isinstance(notes, list) and notes else None,
                "message": f"Fusion engine suggests a {posture or 'balanced'} stance. Align today's plan before acting.",
            }
        )

    if pending_follow_up:
        touchpoints.append(
            {
                "kind": "scheduled_follow_up",
                "scheduled_at": pending_follow_up.get("scheduled_at"),
                "template": pending_follow_up.get("template"),
                "message": "Reminder queued. Expect a coach check-in at the scheduled time.",
            }
        )

    return touchpoints


def build_companion_payload(
    *,
    user_id: str,
    persona: PersonaConfig,
    sentiment_score: float,
    sentiment_label: str,
    psychology_score: PsychologyScore,
    behaviour_profile: Optional[Dict[str, Any]],
    behaviour_insights: Optional[Dict[str, Any]],
    memory_overview: Optional[Dict[str, Any]],
    plan: Plan,
    execution: Optional[Dict[str, Any]],
    fusion_payload: Optional[Dict[str, Any]],
    pending_follow_up: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    mood_label = _derive_mood_label(memory_overview, psychology_score.level, sentiment_score)
    mood_confidence = _compute_mood_confidence(memory_overview, mood_label)

    trend = _summarise_trend(behaviour_insights)
    execution_summary, has_recent_execution = _extract_execution_summary(plan, execution)
    reflection_questions = _build_reflection_questions(behaviour_insights, execution_summary)
    touchpoints = _build_touchpoints(
        persona=persona,
        mood_label=mood_label,
        behaviour_insights=behaviour_insights,
        fusion_payload=fusion_payload,
        pending_follow_up=pending_follow_up,
    )

    metrics = (behaviour_insights or {}).get("metrics") or {}
    mood_payload = {
        "label": mood_label,
        "confidence": mood_confidence,
        "sentiment": {
            "label": sentiment_label,
            "score": round(float(sentiment_score), 3) if sentiment_score is not None else None,
        },
        "psychology": {
            "score": psychology_score.score,
            "level": psychology_score.level,
        },
        "trend": trend,
    }

    behaviour_snapshot = {
        "prompts_total": metrics.get("prompts_total"),
        "executions_total": metrics.get("executions_total"),
        "execution_rate": metrics.get("execution_rate"),
        "failure_rate": metrics.get("failure_rate"),
    }

    follow_up_summary = None
    if pending_follow_up:
        follow_up_summary = {
            "scheduled_at": pending_follow_up.get("scheduled_at"),
            "template": pending_follow_up.get("template"),
        }

    payload = {
        "user_id": user_id,
        "generated_at": datetime.now(tz=UTC).isoformat(),
        "persona": persona.as_dict(),
        "mood": mood_payload,
        "touchpoints": touchpoints,
        "self_review": {
            "has_recent_execution": has_recent_execution,
            "summary": execution_summary,
            "reflection_questions": reflection_questions,
            "behaviour_snapshot": behaviour_snapshot,
        },
    }

    if behaviour_profile:
        payload["behaviour_profile"] = behaviour_profile
    if follow_up_summary:
        payload["next_follow_up"] = follow_up_summary

    return payload