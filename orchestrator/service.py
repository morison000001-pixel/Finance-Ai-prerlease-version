"""Shared orchestration helpers for CLI and API entrypoints."""
from __future__ import annotations

from contextlib import nullcontext
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from .audit import write_audit_entry
from .behaviour import BehaviourStore
from .coach import (
    PersonaConfig,
    follow_up_from_preferences,
    follow_up_metadata,
    next_follow_up_timestamp,
    persona_metadata,
    resolve_persona,
)
from .coach_followups import ensure_next_follow_up
from .coach_companion import build_companion_payload
from .executor import ExecutionError, execute_plan
from .metrics import instrument_prompt
from .guardrails import (
    GuardrailViolation,
    acquire_execution_slot,
    enforce_plan_policies,
    max_concurrent_executions,
    signal_disclaimer_required,
    signal_disclaimer_text,
)
from .intent_router import interpret_prompt
from .plan_builder import build_plan
from .conversation.models import GuardrailPlanStatus
from .response_schema import build_response_envelope
from .market_pulse import attach_market_pulse
from .market_intelligence import attach_market_intelligence
from .psychology.sentiment import classify_sentiment
from .psychology.bias import detect_biases
from .psychology.score import compute_psychology_score
from .psychology.recommendations import generate_recommendations
from .psychology.conditioning import generate_conditioning_plan
from .signal_fusion import attach_signal_fusion


def _normalize_execution_status(execution: Optional[Dict[str, Any]]) -> str:
    if not execution:
        return "NOT_EXECUTED"
    status = execution.get("status")
    if not status:
        return "NOT_EXECUTED"
    if isinstance(status, str):
        return status.upper()
    return str(status).upper()


def _derive_guardrail_plan_status(
    *,
    execution_status: str,
    has_errors: bool,
    has_warnings: bool,
    cooldown_active: bool,
    dry_run: bool,
) -> GuardrailPlanStatus:
    if dry_run:
        return GuardrailPlanStatus.IDLE
    if cooldown_active or execution_status.startswith("BLOCKED_COOLDOWN"):
        return GuardrailPlanStatus.COOLDOWN
    if has_errors:
        return GuardrailPlanStatus.ERROR
    if execution_status == "SUCCEEDED":
        return GuardrailPlanStatus.SUCCESS
    if has_warnings or execution_status in {"PARTIAL", "UNSUPPORTED"}:
        return GuardrailPlanStatus.WARNING
    if execution_status in {"RUNNING", "IN_PROGRESS"}:
        return GuardrailPlanStatus.IN_PROGRESS
    if execution_status in {"NOT_EXECUTED", "PENDING", "SKIPPED"}:
        return GuardrailPlanStatus.IDLE
    return GuardrailPlanStatus.IN_PROGRESS


def _persist_guardrail_state(
    *,
    store: Optional[BehaviourStore],
    conversation_id: Optional[str],
    acknowledged: Optional[bool],
    plan_status: GuardrailPlanStatus,
    cooldown_active: bool,
) -> None:
    if store is None or not conversation_id:
        return
    try:
        store.upsert_guardrail_state(
            conversation_id,
            acknowledged=acknowledged,
            cooldown_active=cooldown_active,
            plan_status=plan_status.value,
        )
    except Exception:
        # Guardrail persistence is best-effort; failures must not block responses.
        pass


@instrument_prompt
def orchestrate_prompt(
    prompt: str,
    user_id: str = "demo-user",
    *,
    conversation_id: Optional[str] = None,
    execute: bool = False,
    dry_run: bool = False,
    synthetic: bool = False,
    audit: bool = True,
    audit_base_dir: Optional[Path] = None,
    override_cooldown: bool = False,
    persona: Optional[str] = None,
    tone: Optional[str] = None,
    follow_up_opt_in: Optional[bool] = None,
    signal_disclaimer_acknowledged: bool = False,
) -> Dict[str, Any]:
    """Run the prompt orchestrator pipeline and return the response envelope.

    The implementation mirrors the CLI behaviour while exposing a reusable
    function for API consumers. Heavy execution hooks remain lazy—plans are
    only executed when explicitly requested via ``execute`` or ``dry_run``.
    """

    request_started = datetime.now(tz=UTC)
    intent_result = interpret_prompt(prompt)
    plan = build_plan(intent_result, user_id=user_id)

    if synthetic:
        for job in plan.jobs:
            payload = job.setdefault("payload", {})
            dataset = payload.setdefault("dataset", {})
            dataset["source"] = "synthetic"
            dataset.setdefault("lookback", "3d")

    enforce_plan_policies(user_id=user_id, intent=intent_result, plan=plan)

    requires_disclaimer = signal_disclaimer_required(intent_result, plan)
    disclaimer_text = signal_disclaimer_text() if requires_disclaimer else None

    behaviour_store = BehaviourStore.from_env()
    guardrail_state: Optional[Dict[str, Any]] = None
    effective_disclaimer_acknowledged = bool(signal_disclaimer_acknowledged)

    if (
        behaviour_store is not None
        and conversation_id
        and not effective_disclaimer_acknowledged
    ):
        try:
            guardrail_state = behaviour_store.fetch_guardrail_state(conversation_id)
        except Exception:
            guardrail_state = None
        if guardrail_state and guardrail_state.get("acknowledged"):
            effective_disclaimer_acknowledged = True

    if execute and requires_disclaimer and not effective_disclaimer_acknowledged:
        raise GuardrailViolation(
            code="SignalDisclaimerRequired",
            message="Risk disclaimer acknowledgement required before executing signal jobs",
            status_code=412,
            details={"disclaimer": disclaimer_text},
        )

    execution_context = (
        acquire_execution_slot(
            user_id=user_id,
            limit=max_concurrent_executions(),
        )
        if execute
        else nullcontext()
    )

    execution: Optional[Dict[str, Any]] = None
    behaviour_profile = behaviour_store.fetch_profile(user_id) if behaviour_store else None
    active_cooldown = behaviour_store.get_active_cooldown(user_id) if behaviour_store else None
    coach_settings = behaviour_store.get_coach_settings(user_id) if behaviour_store else None
    behaviour_insights: Optional[Dict[str, Any]] = None
    memory_data: Optional[Dict[str, Any]] = None
    cooldown_blocked = bool(active_cooldown and not override_cooldown)

    if execute or dry_run:
        with execution_context:
            if cooldown_blocked:
                execution = {
                    "status": "BLOCKED_COOLDOWN",
                    "jobs": [],
                    "post_processors": plan.post_processors,
                    "errors": [
                        {
                            "code": "PsychologyCooldown",
                            "message": "Active psychology cooldown prevents execution",
                        }
                    ],
                }
            else:
                try:
                    execution = execute_plan(plan, dry_run=dry_run)
                except ExecutionError as exc:
                    execution = {
                        "status": "FAILED",
                        "jobs": [],
                        "post_processors": plan.post_processors,
                        "errors": [
                            {
                                "code": "ExecutionError",
                                "message": str(exc),
                            }
                        ],
                    }

    data_fetch = execution.get("data_fetch") if execution else None

    envelope = build_response_envelope(
        prompt=prompt,
        user_id=user_id,
        intent=intent_result,
        plan=plan,
        execution=execution,
        started_at=request_started,
        finished_at=datetime.now(tz=UTC),
        data_fetch=data_fetch,
        flags={
            "dry_run": dry_run,
            "execute": execute,
            "synthetic": synthetic,
            "override_cooldown": override_cooldown,
        },
    )

    attach_market_pulse(envelope)

    if requires_disclaimer:
        compliance = envelope.setdefault("metadata", {}).setdefault("compliance", {})
        compliance["signal_disclaimer"] = disclaimer_text or signal_disclaimer_text()
        compliance["ack_required"] = True
    compliance["acknowledged"] = effective_disclaimer_acknowledged

    sentiment = classify_sentiment(prompt)
    envelope.setdefault("metadata", {}).setdefault("sentiment", {
        "score": sentiment.score,
        "label": sentiment.label,
    })

    bias_flags = detect_biases(
        sentiment_score=sentiment.score,
        behaviour_profile=behaviour_profile,
        prompt=prompt,
    )

    psychology_artifacts = envelope.setdefault("artifacts", {}).setdefault("psychology", {})

    bias_payload = [
        {
            "bias": flag.bias,
            "severity": flag.severity,
            "rationale": flag.rationale,
        }
        for flag in bias_flags
    ]

    if bias_payload:
        psychology_artifacts["bias_flags"] = bias_payload
    else:
        psychology_artifacts.pop("bias_flags", None)

    score = compute_psychology_score(
        sentiment_score=sentiment.score,
        behaviour_profile=behaviour_profile,
        bias_flags=bias_flags,
    )
    psychology_artifacts["score_card"] = score.as_dict()

    recommendations = generate_recommendations(
        score=score,
        bias_flags=bias_flags,
        behaviour_profile=behaviour_profile,
    )
    recommendation_payload = [recommendation.as_dict() for recommendation in recommendations]
    if recommendation_payload:
        psychology_artifacts["recommendations"] = recommendation_payload
    else:
        psychology_artifacts.pop("recommendations", None)

    metadata = envelope.setdefault("metadata", {})
    psychology_meta = metadata.setdefault("psychology", {})
    if active_cooldown:
        psychology_meta["cooldown"] = {
            **active_cooldown,
            "override_used": override_cooldown,
        }
        psychology_artifacts["cooldown"] = active_cooldown
        warning_message = (
            "Psychology cooldown active; execution blocked"
            if cooldown_blocked and (execute or dry_run)
            else "Psychology cooldown active"
        )
        envelope.setdefault("warnings", []).append(warning_message)
    elif cooldown_blocked:
        envelope.setdefault("warnings", []).append("Psychology cooldown blocked execution")

    persona_settings = (coach_settings or {}).get("persona") or {}
    follow_settings = (coach_settings or {}).get("follow_up") or {}

    persona_name = persona or persona_settings.get("name")
    persona_tone = tone or persona_settings.get("tone")
    persona_config = resolve_persona(persona_name, persona_tone)

    stored_traits = tuple(persona_settings.get("traits") or ())
    stored_language = persona_settings.get("language")
    if stored_traits:
        persona_config = PersonaConfig(
            name=persona_config.name,
            tone=persona_config.tone,
            traits=stored_traits,
            language=persona_config.language,
        )
    if stored_language:
        persona_config = PersonaConfig(
            name=persona_config.name,
            tone=persona_config.tone,
            traits=persona_config.traits,
            language=stored_language,
        )

    if follow_up_opt_in is None:
        follow_up_enabled = bool(follow_settings.get("enabled")) if follow_settings else False
    else:
        follow_up_enabled = follow_up_opt_in

    follow_up_config = follow_up_from_preferences(follow_up_enabled, follow_settings)

    persona_meta = persona_metadata(persona_config)
    follow_meta = follow_up_metadata(follow_up_config)

    coach_meta = metadata.setdefault("coach", {})
    coach_meta["persona"] = persona_meta
    coach_meta["follow_up"] = follow_meta

    conversation_meta = metadata.setdefault("conversation", {})
    conversation_meta.setdefault("persona", persona_meta["persona"])
    conversation_meta.setdefault("tone", persona_meta["tone"])
    conversation_meta.setdefault("follow_up_enabled", follow_meta["enabled"])

    coach_artifacts = envelope.setdefault("artifacts", {}).setdefault("coach", {})
    coach_artifacts["persona"] = persona_meta
    coach_artifacts["follow_up"] = follow_meta

    if coach_settings and coach_settings.get("updated_at"):
        coach_meta["updated_at"] = coach_settings["updated_at"]
        coach_artifacts["updated_at"] = coach_settings["updated_at"]

    pending_follow_up: Optional[Dict[str, Any]] = None
    conditioning_plan: Optional[Dict[str, Any]] = None

    if behaviour_store:
        if override_cooldown and active_cooldown:
            behaviour_store.clear_cooldown(user_id)

        pending_follow_up = behaviour_store.get_next_pending_follow_up(user_id)

        should_persist_coach = (
            coach_settings is None
            or persona is not None
            or tone is not None
            or follow_up_opt_in is not None
        )

        if should_persist_coach:
            behaviour_store.upsert_coach_settings(
                user_id=user_id,
                persona=persona_config.name,
                tone=persona_config.tone,
                traits=list(persona_config.traits),
                language=persona_config.language,
                follow_up_enabled=follow_meta["enabled"],
                follow_up_frequency=follow_meta["frequency"],
                follow_up_time=follow_meta["local_time"],
                follow_up_topics=follow_meta["topics"],
            )
            coach_settings = behaviour_store.get_coach_settings(user_id)
            if coach_settings and coach_settings.get("updated_at"):
                coach_meta["updated_at"] = coach_settings["updated_at"]
                coach_artifacts["updated_at"] = coach_settings["updated_at"]

        behaviour_profile_candidate = behaviour_store.fetch_profile(user_id)
        if behaviour_profile_candidate:
            behaviour_profile = behaviour_profile_candidate

        behaviour_insights = behaviour_store.fetch_behaviour_insights(user_id=user_id)
        scorecard_summary = behaviour_store.fetch_financial_psychology_score(user_id=user_id)

        behaviour_artifacts = envelope.setdefault("artifacts", {}).setdefault("behaviour", {})
        if behaviour_profile:
            behaviour_artifacts["profile"] = behaviour_profile
        behaviour_artifacts["insights"] = behaviour_insights

        behaviour_meta = metadata.setdefault("behaviour", {})
        if behaviour_insights:
            metrics = behaviour_insights.get("metrics", {})
            behaviour_meta["execution_rate"] = metrics.get("execution_rate")
            behaviour_meta["failure_rate"] = metrics.get("failure_rate")

        if scorecard_summary:
            psychology_artifacts["scorecard"] = scorecard_summary
            psychology_meta["scorecard"] = {
                "score": scorecard_summary.get("score"),
                "level": scorecard_summary.get("level"),
                "trend": scorecard_summary.get("trend"),
            }

        accepted_recommendation = bool(conversation_meta.get("accepted_recommendation", False))
        intent_name_value = getattr(intent_result, "name", None) or getattr(intent_result, "intent", None)

        behaviour_store.record_conversation_memory(
            user_id=user_id,
            prompt=prompt,
            intent_name=intent_name_value,
            sentiment_score=sentiment.score,
            sentiment_label=sentiment.label,
            psychology_level=score.level,
            accepted_recommendation=accepted_recommendation,
        )

        memory_artifacts = envelope.setdefault("artifacts", {}).setdefault("memory", {})
        memory_data = behaviour_store.fetch_conversation_memory(user_id=user_id, limit=10)
        memory_artifacts.update(memory_data)
        overview = (memory_data or {}).get("overview", {})
        if overview:
            conversation_meta.setdefault("recent_mood", overview.get("recent_mood"))
            conversation_meta.setdefault("memory_entries", overview.get("total_entries"))

        enhanced_bias_flags = detect_biases(
            sentiment_score=sentiment.score,
            behaviour_profile=behaviour_profile,
            prompt=prompt,
            memory_overview=overview,
            behaviour_insights=behaviour_insights,
        )
        if enhanced_bias_flags:
            bias_flags = enhanced_bias_flags

        bias_payload = [
            {
                "bias": flag.bias,
                "severity": flag.severity,
                "rationale": flag.rationale,
            }
            for flag in bias_flags
        ]
        if bias_payload:
            psychology_artifacts["bias_flags"] = bias_payload
        else:
            psychology_artifacts.pop("bias_flags", None)

        recommendations = generate_recommendations(
            score=score,
            bias_flags=bias_flags,
            behaviour_profile=behaviour_profile,
        )
        recommendation_payload = [recommendation.as_dict() for recommendation in recommendations]
        if recommendation_payload:
            psychology_artifacts["recommendations"] = recommendation_payload
        else:
            psychology_artifacts.pop("recommendations", None)

        existing_cooldown_minutes = next(
            (
                int(rec.get("cooldown_minutes", 0))
                for rec in recommendation_payload
                if rec.get("cooldown_minutes")
            ),
            0,
        ) or None

        conditioning_plan = generate_conditioning_plan(
            score=score,
            bias_flags=bias_flags,
            sentiment_label=sentiment.label,
            existing_cooldown_minutes=existing_cooldown_minutes,
        )
        if conditioning_plan.get("exercises"):
            psychology_artifacts["conditioning"] = conditioning_plan["exercises"]
        else:
            psychology_artifacts.pop("conditioning", None)

        behaviour_store.record_psychology_snapshot(
            user_id=user_id,
            sentiment_score=sentiment.score,
            sentiment_label=sentiment.label,
            psychology_score=score.score,
            psychology_level=score.level,
            bias_flags=bias_payload,
            recommendations=recommendation_payload,
        )

        summary = behaviour_store.fetch_psychology_summary(user_id=user_id)
        psychology_artifacts["summary"] = summary

        behaviour_store.update_from_envelope(envelope)

        cooldown_minutes: List[int] = []
        for rec in recommendation_payload:
            minutes = rec.get("cooldown_minutes")
            if minutes:
                cooldown_minutes.append(int(minutes))
        plan_cooldown = conditioning_plan.get("cooldown") if conditioning_plan else None
        if plan_cooldown and plan_cooldown.get("minutes"):
            cooldown_minutes.append(int(plan_cooldown["minutes"]))

        if cooldown_minutes:
            longest_minutes = max(cooldown_minutes)
            if longest_minutes > 0 and (not active_cooldown or override_cooldown):
                behaviour_store.upsert_cooldown(
                    user_id=user_id,
                    minutes=longest_minutes,
                    reason=(plan_cooldown.get("reason") if plan_cooldown else "Psychology cooldown"),
                )
                active_cooldown = behaviour_store.get_active_cooldown(user_id)
                psychology_meta["cooldown"] = {
                    **active_cooldown,
                    "override_used": override_cooldown,
                }
                psychology_artifacts["cooldown"] = active_cooldown

        follow_up_context = {
            "trigger": "prompt_logged",
            "sentiment": {
                "score": sentiment.score,
                "label": sentiment.label,
            },
            "psychology_level": score.level,
        }
        if prompt:
            follow_up_context["prompt_preview"] = prompt[:160]

        ensured = ensure_next_follow_up(
            store=behaviour_store,
            user_id=user_id,
            persona=persona_config,
            follow_up=follow_up_config,
            reference_time=request_started,
            extra_context=follow_up_context,
        )
        if ensured:
            pending_follow_up = ensured

    if conditioning_plan is None:
        fallback_cooldown = next(
            (
                int(rec.get("cooldown_minutes", 0))
                for rec in recommendation_payload
                if rec.get("cooldown_minutes")
            ),
            0,
        ) or None
        conditioning_plan = generate_conditioning_plan(
            score=score,
            bias_flags=bias_flags,
            sentiment_label=sentiment.label,
            existing_cooldown_minutes=fallback_cooldown,
        )
        if conditioning_plan.get("exercises"):
            psychology_artifacts["conditioning"] = conditioning_plan["exercises"]

    next_follow_at = pending_follow_up["scheduled_at"] if pending_follow_up else next_follow_up_timestamp(follow_up_config)
    if next_follow_at:
        coach_meta["next_follow_up_at"] = next_follow_at
        coach_artifacts["next_follow_up_at"] = next_follow_at
    else:
        coach_meta.pop("next_follow_up_at", None)
        coach_artifacts.pop("next_follow_up_at", None)

    if pending_follow_up:
        coach_artifacts["pending_follow_up"] = pending_follow_up
    else:
        coach_artifacts.pop("pending_follow_up", None)

    attach_market_intelligence(
        envelope=envelope,
        plan=plan,
        behaviour_insights=behaviour_insights,
    )

    attach_signal_fusion(envelope=envelope, plan=plan)

    fusion_payload = (
        envelope.get("artifacts", {})
        .get("fusion", {})
        .get("internal_signal")
    )

    companion_payload = build_companion_payload(
        user_id=user_id,
        persona=persona_config,
        sentiment_score=sentiment.score,
        sentiment_label=sentiment.label,
        psychology_score=score,
        behaviour_profile=behaviour_profile,
        behaviour_insights=behaviour_insights,
        memory_overview=(memory_data or {}).get("overview") if memory_data else None,
        plan=plan,
        execution=envelope.get("execution"),
        fusion_payload=fusion_payload,
        pending_follow_up=pending_follow_up,
    )

    coach_artifacts["companion"] = companion_payload
    coach_meta["mood"] = companion_payload["mood"]
    coach_meta["self_review"] = {
        "has_recent_execution": companion_payload["self_review"]["has_recent_execution"],
    }
    coach_meta["behaviour_snapshot"] = companion_payload["self_review"]["behaviour_snapshot"]

    conversation_meta.setdefault("mood", companion_payload["mood"]["label"])

    if audit:
        write_audit_entry(envelope, base_dir=audit_base_dir)

    execution_status = _normalize_execution_status(envelope.get("execution"))
    cooldown_active_flag = bool(active_cooldown) or execution_status.startswith("BLOCKED_COOLDOWN")
    has_errors = bool(envelope.get("errors"))
    has_warnings = bool(envelope.get("warnings"))
    plan_status = _derive_guardrail_plan_status(
        execution_status=execution_status,
        has_errors=has_errors,
        has_warnings=has_warnings,
        cooldown_active=cooldown_active_flag,
        dry_run=dry_run,
    )

    _persist_guardrail_state(
        store=behaviour_store,
    conversation_id=conversation_id,
    acknowledged=effective_disclaimer_acknowledged if requires_disclaimer else None,
        plan_status=plan_status,
        cooldown_active=cooldown_active_flag,
    )

    return envelope