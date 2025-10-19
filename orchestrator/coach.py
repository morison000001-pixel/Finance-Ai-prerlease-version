"""Conversation coaching persona and follow-up management."""
from __future__ import annotations

import os
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, time, timedelta
from typing import Any, Dict, Optional, Tuple

__all__ = [
    "PersonaConfig",
    "FollowUpConfig",
    "resolve_persona",
    "build_follow_up_config",
    "persona_metadata",
    "follow_up_metadata",
    "parse_local_time",
    "next_follow_up_timestamp",
    "follow_up_from_preferences",
    "available_personas",
]

_DEFAULT_PERSONA = "calm_coach"


@dataclass(slots=True)
class PersonaConfig:
    name: str
    tone: str
    traits: Tuple[str, ...]
    language: Optional[str] = None

    def as_dict(self) -> Dict[str, Any]:
        payload = asdict(self)
        payload["traits"] = list(self.traits)
        return payload


@dataclass(slots=True)
class FollowUpConfig:
    enabled: bool
    frequency: str
    local_time: Optional[time] = None
    topics: Tuple[str, ...] = ()

    def as_dict(self) -> Dict[str, Any]:
        return {
            "enabled": self.enabled,
            "frequency": self.frequency,
            "local_time": self.local_time.isoformat(timespec="minutes") if self.local_time else None,
            "topics": list(self.topics),
        }


_PERSONA_REGISTRY: Dict[str, PersonaConfig] = {
    "calm_coach": PersonaConfig(
        name="calm_coach",
        tone="calm",
        traits=("empathetic", "patient", "data_driven"),
    ),
    "strict_mentor": PersonaConfig(
        name="strict_mentor",
        tone="direct",
        traits=("no_nonsense", "risk_alert", "habit_enforcer"),
    ),
    "upbeat_partner": PersonaConfig(
        name="upbeat_partner",
        tone="encouraging",
        traits=("motivational", "celebrates_wins", "reinforces_disciplines"),
    ),
    "precise_strategist": PersonaConfig(
        name="precise_strategist",
        tone="precise",
        traits=("data_dense", "structured", "risk_balanced"),
    ),
}


def resolve_persona(name: Optional[str], tone_override: Optional[str]) -> PersonaConfig:
    persona = _PERSONA_REGISTRY.get(name or "", _PERSONA_REGISTRY[_DEFAULT_PERSONA])
    if tone_override:
        persona = PersonaConfig(
            name=persona.name,
            tone=tone_override,
            traits=persona.traits,
            language=persona.language,
        )
    return persona


def build_follow_up_config(opt_in: bool) -> FollowUpConfig:
    if not opt_in:
        return FollowUpConfig(enabled=False, frequency="none")

    default_time_str = os.getenv("AI_COACH_FOLLOWUP_TIME", "09:00")
    try:
        hour, minute = map(int, default_time_str.split(":"))
        default_time = time(hour=hour, minute=minute)
    except Exception:
        default_time = time(hour=9, minute=0)

    topics_env = os.getenv("AI_COACH_FOLLOWUP_TOPICS", "self_review,market_check")
    topics = tuple(topic.strip() for topic in topics_env.split(",") if topic.strip())

    return FollowUpConfig(
        enabled=True,
        frequency=os.getenv("AI_COACH_FOLLOWUP_FREQUENCY", "daily"),
        local_time=default_time,
        topics=topics,
    )


def persona_metadata(persona: PersonaConfig) -> Dict[str, Any]:
    return {
        "persona": persona.name,
        "tone": persona.tone,
        "traits": list(persona.traits),
        "language": persona.language,
    }


def follow_up_metadata(config: FollowUpConfig) -> Dict[str, Any]:
    return {
        "enabled": config.enabled,
        "frequency": config.frequency,
        "local_time": config.local_time.isoformat(timespec="minutes") if config.local_time else None,
        "topics": list(config.topics),
    }


def parse_local_time(value: Optional[str]) -> Optional[time]:
    if not value:
        return None
    try:
        hour, minute = map(int, value.split(":"))
        return time(hour=hour, minute=minute)
    except Exception:
        return None


def next_follow_up_timestamp(config: FollowUpConfig, *, reference: Optional[datetime] = None) -> Optional[str]:
    if not config.enabled:
        return None

    baseline = reference or datetime.now(tz=UTC)
    when = baseline
    if config.frequency == "daily" and config.local_time:
        candidate = baseline.replace(hour=config.local_time.hour, minute=config.local_time.minute, second=0, microsecond=0)
        if candidate <= baseline:
            when = candidate + timedelta(days=1)
        else:
            when = candidate
    elif config.frequency == "weekly" and config.local_time:
        candidate = baseline.replace(hour=config.local_time.hour, minute=config.local_time.minute, second=0, microsecond=0)
        if candidate <= baseline:
            when = candidate + timedelta(days=7)
        else:
            when = candidate
    else:
        when = baseline + timedelta(days=1)

    return when.isoformat()


def follow_up_from_preferences(enabled: bool, stored: Optional[Dict[str, Any]] = None) -> FollowUpConfig:
    if not enabled:
        return FollowUpConfig(enabled=False, frequency="none")

    stored = stored or {}
    stored_enabled = bool(stored.get("enabled"))
    stored_frequency = stored.get("frequency")
    stored_topics = tuple(stored.get("topics") or ())
    stored_time = parse_local_time(stored.get("time") or stored.get("local_time"))

    has_meaningful_schedule = (
        stored_enabled
        or stored_topics
        or stored_time is not None
        or (stored_frequency and stored_frequency.lower() != "none")
    )

    if has_meaningful_schedule:
        frequency = stored_frequency or "daily"
        if frequency.lower() == "none":
            frequency = "daily"
        return FollowUpConfig(
            enabled=True,
            frequency=frequency,
            local_time=stored_time,
            topics=stored_topics,
        )

    return build_follow_up_config(True)


def available_personas() -> Dict[str, PersonaConfig]:
    """Return a copy of the registered persona catalog."""

    return dict(_PERSONA_REGISTRY)