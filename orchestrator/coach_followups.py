"""Utilities for scheduling and retrieving coach follow-up touchpoints."""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Dict, Optional

from .behaviour import BehaviourStore
from .coach import FollowUpConfig, PersonaConfig, follow_up_metadata, next_follow_up_timestamp, persona_metadata

__all__ = [
    "ensure_next_follow_up",
    "plan_follow_up_context",
]


def plan_follow_up_context(
    *,
    persona: PersonaConfig,
    follow_up: FollowUpConfig,
    extra_context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    context = {
        "persona": persona_metadata(persona),
        "follow_up": follow_up_metadata(follow_up),
    }
    if extra_context:
        context.update(extra_context)
    return context


def ensure_next_follow_up(
    *,
    store: BehaviourStore,
    user_id: str,
    persona: PersonaConfig,
    follow_up: FollowUpConfig,
    reference_time: Optional[datetime] = None,
    extra_context: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    if not follow_up.enabled:
        store.cancel_pending_follow_ups(user_id)
        return None

    scheduled_at = next_follow_up_timestamp(follow_up, reference=reference_time)
    if not scheduled_at:
        return None

    existing = store.get_next_pending_follow_up(user_id)
    if existing and existing.get("scheduled_at") and existing["scheduled_at"] <= scheduled_at:
        return existing

    context = plan_follow_up_context(persona=persona, follow_up=follow_up, extra_context=extra_context)
    template = _resolve_template_name(follow_up)
    return store.enqueue_follow_up(
        user_id=user_id,
        scheduled_at=scheduled_at,
        template=template,
        context=context,
    )


def _resolve_template_name(follow_up: FollowUpConfig) -> str:
    frequency = (follow_up.frequency or "").lower()
    if frequency == "daily":
        return "coach_daily_check_in"
    if frequency == "weekly":
        return "coach_weekly_review"
    return "coach_follow_up"
