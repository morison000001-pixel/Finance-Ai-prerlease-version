"""FastAPI surface that exposes the orchestrator as a conversational service."""
from __future__ import annotations

import asyncio
import os
import time
from pathlib import Path
from datetime import UTC, datetime
from typing import Any, Dict, Iterable, List, Optional
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Query, Request, Response

from analytics.feature_store import FeatureStoreUnavailable, list_indicator_leaderboard, list_trade_metrics
from ml.insights import (
    get_explainability_engine,
    get_indicator_combination_recommender,
    get_meta_evaluator,
)

from .. import audit
from ..behaviour import BehaviourStore
from ..coach import resolve_persona
from ..guardrails import GuardrailViolation
from ..market_pulse import compute_market_pulse
from ..indicator_registry import load_registry
from ..metrics import (
    export_metrics,
    record_guardrail_audit_freshness,
    record_http_request,
    record_indicator_leaderboard_freshness,
)
from ..catalog_service import (
    CatalogFilters,
    build_indicator_explorer_snapshot,
    list_catalog_indicators,
    list_catalog_strategies,
)
from ..strategy_compiler import IndicatorSpec, StrategyBlueprint, compile_strategy
from ..service import orchestrate_prompt
from ..surfaces import DashboardSurface, SurfaceUnavailable, build_dashboard_surface
from .models import (
    ConversationHistoryResponse,
    ConversationMemoryResponse,
    BehaviourInsightsResponse,
    BehaviourProfileResponse,
    ConversationRequest,
    ConversationResponse,
    CoachSettingsResponse,
    CoachSettingsUpdateRequest,
    FollowUpDeliveryRequest,
    FollowUpDueResponse,
    FollowUpItem,
    FollowUpSchedule,
    PersonaStyle,
    MarketPulseSnapshotResponse,
    FinancialPsychologyScoreResponse,
    PsychologyCooldownResponse,
    PsychologyHistoryResponse,
    PsychologySummaryResponse,
    StrategyPreviewRequest,
    StrategyPreviewResponse,
    TradeMetricsEntry,
    TradeMetricsListResponse,
    IndicatorLeaderboardEntry,
    IndicatorLeaderboardResponse,
    IndicatorCatalogIndicator,
    IndicatorExplorerResponse,
    StrategyBlueprintSummary,
    StrategyIndicatorSummary,
    StrategyDefinitionSummary,
    SignalExecutionRequestPayload,
    SignalExecutionResponsePayload,
    DatasetRequestPayload,
    DatasetRequestResponse,
    BacktestRequestPayload,
    BacktestRequestResponse,
    DashboardSurfaceResponse,
    GuardrailAcknowledgeRequest,
    GuardrailAcknowledgeResponse,
    GuardrailAuditEventRequest,
    GuardrailAuditEventResponse,
    GuardrailAuditHistoryResponse,
    GuardrailOverrideRequest,
    GuardrailOverrideResponse,
    GuardrailPlanStatus,
    GuardrailStatusResponse,
    GuardrailAuditEvent,
    GuardrailAuditCollectionResponse,
)
from .history import fetch_conversation_history
from ..signal_execution import SignalExecutionError, submit_signal_execution
from ..dataset_requests import DatasetRequestError, submit_dataset_request
from ..backtest_requests import BacktestRequestError, submit_backtest_request

app = FastAPI(
    title="Finance-AI Conversation API",
    version="0.1.0",
    summary="Lazy orchestration layer for chat-driven trading copilots.",
)


@app.middleware("http")
async def http_metrics_middleware(request: Request, call_next):
    start = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        duration = time.perf_counter() - start
        record_http_request(request.method, _route_label(request), 500, duration)
        raise

    duration = time.perf_counter() - start
    record_http_request(request.method, _route_label(request), response.status_code, duration)
    return response


DEFAULT_GUARDRAIL_PLAN_STATUS = GuardrailPlanStatus.IDLE
IN_PROGRESS_GUARDRAIL_PLAN_STATUS = GuardrailPlanStatus.IN_PROGRESS


ACKNOWLEDGEMENT_EVENT_TYPES = [
    "guardrail_acknowledged",
    "guardrail_acknowledgement_revoked",
]


OVERRIDE_EVENT_TYPES = [
    "override_requested",
    "override_approved",
    "override_rejected",
    "override_failed",
]


def _parse_iso_datetime(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _compute_latest_age_seconds(instants: Iterable[Optional[datetime]]) -> Optional[float]:
    latest: Optional[datetime] = None
    for instant in instants:
        if instant is None:
            continue
        if latest is None or instant > latest:
            latest = instant
    if latest is None:
        return None
    return max(0.0, (datetime.now(tz=UTC) - latest).total_seconds())


def _route_label(request: Request) -> str:
    route = request.scope.get("route")
    if route is not None:
        for attr in ("path_format", "path"):
            value = getattr(route, attr, None)
            if isinstance(value, str) and value:
                return value
    return request.url.path


def _timestamp_ms_to_datetime(timestamp_ms: int) -> datetime:
    try:
        return datetime.fromtimestamp(timestamp_ms / 1000, tz=UTC)
    except (OverflowError, OSError, ValueError):
        return datetime.now(tz=UTC)


def _default_guardrail_status(conversation_id: str) -> GuardrailStatusResponse:
    now_ts = datetime.now(tz=UTC).isoformat()
    return GuardrailStatusResponse(
        conversation_id=conversation_id,
        status=DEFAULT_GUARDRAIL_PLAN_STATUS,
        acknowledged=False,
        cooldown_active=False,
        last_updated=now_ts,
    )


def _build_coach_settings_response(user_id: str, settings: Optional[Dict[str, Any]]) -> CoachSettingsResponse:
    if not settings:
        default_persona = resolve_persona(None, None)
        default_style = PersonaStyle(
            name=default_persona.name,
            tone=default_persona.tone,
            traits=list(default_persona.traits),
            language=default_persona.language,
        )
        return CoachSettingsResponse(
            user_id=user_id,
            persona=default_style,
            follow_up_enabled=False,
            follow_up_schedule=None,
            updated_at=None,
        )

    persona_info = settings.get("persona") or {}
    base_persona = resolve_persona(None, None)
    persona_style = PersonaStyle(
        name=persona_info.get("name") or base_persona.name,
        tone=persona_info.get("tone") or base_persona.tone,
        traits=list(persona_info.get("traits") or []),
        language=persona_info.get("language"),
    )

    follow_info = settings.get("follow_up") or {}
    enabled = bool(follow_info.get("enabled"))
    schedule = None
    if enabled:
        schedule = FollowUpSchedule(
            frequency=follow_info.get("frequency") or "daily",
            local_time=follow_info.get("time") or follow_info.get("local_time"),
            topics=list(follow_info.get("topics") or []),
        )

    return CoachSettingsResponse(
        user_id=user_id,
        persona=persona_style,
        follow_up_enabled=enabled,
        follow_up_schedule=schedule,
        updated_at=settings.get("updated_at"),
    )


def _build_strategy_blueprint_from_request(payload: StrategyPreviewRequest) -> StrategyBlueprint:
    registry = load_registry()

    if payload.indicators:
        specs: List[IndicatorSpec] = []
        for indicator in payload.indicators:
            try:
                definition = registry.get(indicator.id)
            except KeyError as exc:
                raise HTTPException(status_code=404, detail=f"Indicator '{indicator.id}' not found in registry") from exc

            params = {
                name: param.default
                for name, param in definition.parameters.items()
            }
            params.update(indicator.params)

            specs.append(
                IndicatorSpec(
                    id=definition.id,
                    params=params,
                    metadata={
                        "display_name": definition.name,
                        "category": definition.category,
                        "tags": definition.tags,
                    },
                )
            )

        blueprint_name = specs[0].id if len(specs) == 1 else (payload.description or "custom_multi_indicator")
        return StrategyBlueprint(
            name=blueprint_name,
            description=payload.description or "",
            indicators=specs,
        )

    return compile_strategy(payload.description, registry=registry)


def _blueprint_to_summary(blueprint: StrategyBlueprint) -> StrategyBlueprintSummary:
    return StrategyBlueprintSummary(
        name=blueprint.name,
        description=blueprint.description,
        indicators=[
            StrategyIndicatorSummary(
                id=spec.id,
                params=spec.params,
                metadata=spec.metadata,
            )
            for spec in blueprint.indicators
        ],
    )


def _surface_to_response(surface: DashboardSurface) -> DashboardSurfaceResponse:
    dataset_payload = surface.dataset.as_artifact()
    combinations = [combo.as_dict() for combo in surface.indicator_combinations]

    return DashboardSurfaceResponse(
        dataset_id=surface.dataset.dataset_id,
        dataset=dataset_payload,
        summary=surface.summary,
        signals=surface.signals,
        indicator_stats=surface.indicator_stats,
        indicator_combinations=combinations,
        explanations=surface.explanations,
        feature_store=surface.feature_store,
        meta=surface.meta,
        errors=surface.errors,
    )


@app.get("/healthz", tags=["system"])
def healthcheck() -> Dict[str, str]:
    """Lightweight health endpoint for probes."""

    return {"status": "ok"}


@app.get("/metrics", tags=["system"])
def metrics_endpoint() -> Response:
    """Prometheus exposition endpoint for orchestrator metrics."""

    payload = export_metrics()
    return Response(content=payload, media_type="text/plain; version=0.0.4; charset=utf-8")


@app.post("/v1/chat", response_model=ConversationResponse, tags=["chat"])
async def chat_endpoint(payload: ConversationRequest) -> ConversationResponse:
    """Interpret a chat message and return the orchestrator envelope.

    Heavy execution remains opt-in—unless the caller toggles ``execute`` or
    ``dry_run`` we only interpret the prompt and build the plan.
    """

    try:
        envelope = await asyncio.to_thread(
            orchestrate_prompt,
            payload.message,
            user_id=payload.user_id,
            conversation_id=payload.conversation_id,
            execute=payload.execute,
            dry_run=payload.dry_run,
            synthetic=payload.synthetic,
            audit=True,
            override_cooldown=payload.override_cooldown,
            persona=payload.persona,
            tone=payload.tone,
            follow_up_opt_in=payload.follow_up_opt_in,
            signal_disclaimer_acknowledged=bool(payload.accept_signal_disclaimer),
        )
    except GuardrailViolation as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={
                "code": exc.code,
                "message": str(exc),
                "details": exc.details,
            },
        ) from exc

    return ConversationResponse(
        envelope=envelope,
        cached=False,
        message_echo=payload.message,
    )


@app.post("/guardrail/acknowledge", response_model=GuardrailAcknowledgeResponse, tags=["guardrail"])
async def guardrail_acknowledge_endpoint(payload: GuardrailAcknowledgeRequest) -> GuardrailAcknowledgeResponse:
    """Persist guardrail acknowledgement state and emit an audit event."""

    store = BehaviourStore.from_env()
    event_timestamp = _timestamp_ms_to_datetime(payload.timestamp)

    if store is not None:
        await asyncio.to_thread(
            store.upsert_guardrail_state,
            payload.conversation_id,
            acknowledged=payload.acknowledged,
            updated_at=event_timestamp.isoformat(),
        )

    await asyncio.to_thread(
        audit.record_guardrail_event,
        conversation_id=payload.conversation_id,
        event_type="guardrail_acknowledged" if payload.acknowledged else "guardrail_acknowledgement_revoked",
        event_timestamp=event_timestamp,
        payload={"acknowledged": payload.acknowledged},
    )

    return GuardrailAcknowledgeResponse(
        conversation_id=payload.conversation_id,
        acknowledged=payload.acknowledged,
        acknowledged_at=event_timestamp.isoformat(),
    )


@app.post("/guardrail/override", response_model=GuardrailOverrideResponse, tags=["guardrail"])
async def guardrail_override_endpoint(payload: GuardrailOverrideRequest) -> GuardrailOverrideResponse:
    """Record a guardrail override request and publish an audit entry."""

    store = BehaviourStore.from_env()
    override_id = f"ovr-{uuid4()}"
    submitted_at = datetime.now(tz=UTC)

    if store is not None:
        current_state = await asyncio.to_thread(store.fetch_guardrail_state, payload.conversation_id)
        await asyncio.to_thread(
            store.upsert_guardrail_state,
            payload.conversation_id,
            acknowledged=bool(current_state.get("acknowledged")) if current_state else True,
            cooldown_active=bool(current_state.get("cooldown_active")) if current_state else False,
            plan_status=IN_PROGRESS_GUARDRAIL_PLAN_STATUS,
            updated_at=submitted_at.isoformat(),
        )

    event_id = await asyncio.to_thread(
        audit.record_guardrail_event,
        conversation_id=payload.conversation_id,
        event_type="override_requested",
        event_timestamp=submitted_at,
        payload={
            "override_id": override_id,
            "status": "pending",
            "reason": payload.reason,
        },
    )

    return GuardrailOverrideResponse(
        conversation_id=payload.conversation_id,
        override_id=override_id,
        status="pending",
        submitted_at=submitted_at.isoformat(),
        event_id=event_id,
    )


@app.get("/guardrail/status", response_model=GuardrailStatusResponse, tags=["guardrail"])
async def guardrail_status_endpoint(conversation_id: str = Query(..., alias="conversationId")) -> GuardrailStatusResponse:
    """Return the persisted guardrail status for a conversation when available."""

    store = BehaviourStore.from_env()
    if store is None:
        return _default_guardrail_status(conversation_id)

    state = await asyncio.to_thread(store.fetch_guardrail_state, conversation_id)
    if not state:
        return _default_guardrail_status(conversation_id)

    last_updated = state.get("updated_at") or datetime.now(tz=UTC).isoformat()
    plan_status = state.get("plan_status") or DEFAULT_GUARDRAIL_PLAN_STATUS

    return GuardrailStatusResponse(
        conversation_id=conversation_id,
        status=plan_status,
        acknowledged=bool(state.get("acknowledged")),
        cooldown_active=bool(state.get("cooldown_active")),
        last_updated=last_updated,
    )


@app.get("/guardrail/history", response_model=GuardrailAuditHistoryResponse, tags=["guardrail"])
async def guardrail_history_endpoint(
    conversation_id: str = Query(..., alias="conversationId"),
    limit: int = Query(50, ge=1, le=500, description="Maximum number of audit events to return"),
) -> GuardrailAuditHistoryResponse:
    """Return guardrail audit events for the specified conversation."""

    store = BehaviourStore.from_env()
    if store is None:
        return GuardrailAuditHistoryResponse(conversation_id=conversation_id, events=[])

    events = await asyncio.to_thread(
        store.fetch_guardrail_events,
        conversation_id=conversation_id,
        limit=limit,
    )

    event_models = [GuardrailAuditEvent(**event) for event in events]
    record_guardrail_audit_freshness(
        "history",
        _compute_latest_age_seconds(_parse_iso_datetime(event.event_timestamp) for event in event_models),
    )

    return GuardrailAuditHistoryResponse(
        conversation_id=conversation_id,
        events=event_models,
    )


@app.get(
    "/guardrail/audit/acknowledgements",
    response_model=GuardrailAuditCollectionResponse,
    tags=["guardrail"],
)
async def guardrail_acknowledgements_audit_endpoint(
    conversation_id: Optional[str] = Query(None, alias="conversationId"),
    limit: int = Query(50, ge=1, le=500, description="Maximum number of acknowledgement events to return"),
) -> GuardrailAuditCollectionResponse:
    store = BehaviourStore.from_env()
    if store is None:
        return GuardrailAuditCollectionResponse(conversation_id=conversation_id, events=[])

    events = await asyncio.to_thread(
        store.fetch_guardrail_events,
        conversation_id=conversation_id,
        event_types=ACKNOWLEDGEMENT_EVENT_TYPES,
        limit=limit,
    )

    event_models = [GuardrailAuditEvent(**event) for event in events]
    record_guardrail_audit_freshness(
        "acknowledgements",
        _compute_latest_age_seconds(_parse_iso_datetime(event.event_timestamp) for event in event_models),
    )

    return GuardrailAuditCollectionResponse(
        conversation_id=conversation_id,
        events=event_models,
    )


@app.get(
    "/guardrail/audit/overrides",
    response_model=GuardrailAuditCollectionResponse,
    tags=["guardrail"],
)
async def guardrail_overrides_audit_endpoint(
    conversation_id: Optional[str] = Query(None, alias="conversationId"),
    limit: int = Query(50, ge=1, le=500, description="Maximum number of override events to return"),
) -> GuardrailAuditCollectionResponse:
    store = BehaviourStore.from_env()
    if store is None:
        return GuardrailAuditCollectionResponse(conversation_id=conversation_id, events=[])

    events = await asyncio.to_thread(
        store.fetch_guardrail_events,
        conversation_id=conversation_id,
        event_types=OVERRIDE_EVENT_TYPES,
        limit=limit,
    )

    event_models = [GuardrailAuditEvent(**event) for event in events]
    record_guardrail_audit_freshness(
        "overrides",
        _compute_latest_age_seconds(_parse_iso_datetime(event.event_timestamp) for event in event_models),
    )

    return GuardrailAuditCollectionResponse(
        conversation_id=conversation_id,
        events=event_models,
    )


@app.post("/audit/guardrail-event", response_model=GuardrailAuditEventResponse, tags=["audit"])
async def guardrail_audit_event_endpoint(payload: GuardrailAuditEventRequest) -> GuardrailAuditEventResponse:
    """Record a guardrail-related audit event and broadcast it via the event stream."""

    event_timestamp = _timestamp_ms_to_datetime(payload.timestamp)
    event_id = await asyncio.to_thread(
        audit.record_guardrail_event,
        conversation_id=payload.conversation_id,
        event_type=payload.event_type,
        event_timestamp=event_timestamp,
        payload=payload.payload or {},
    )

    return GuardrailAuditEventResponse(event_id=event_id, accepted=True)


@app.get(
    "/v1/users/{user_id}/psychology",
    response_model=PsychologyHistoryResponse,
    tags=["psychology"],
)
async def psychology_history_endpoint(
    user_id: str,
    limit: int = Query(5, ge=1, le=50, description="Number of recent psychology snapshots to fetch"),
) -> PsychologyHistoryResponse:
    """Return the recent psychology snapshots for a given user.

    Requires ``AI_BEHAVIOUR_STORE_PATH`` to be configured so the orchestrator can
    persist behavioural analytics into the SQLite store.
    """

    store = BehaviourStore.from_env()
    if store is None:
        raise HTTPException(status_code=503, detail="Behaviour store not configured")

    history = await asyncio.to_thread(
        store.fetch_recent_psychology,
        user_id,
        limit=limit,
    )

    return PsychologyHistoryResponse(user_id=user_id, history=history)


@app.get(
    "/v1/users/{user_id}/psychology/summary",
    response_model=PsychologySummaryResponse,
    tags=["psychology"],
)
async def psychology_summary_endpoint(
    user_id: str,
    lookback_days: int = Query(7, ge=1, le=90, description="Number of days to include in the summary"),
) -> PsychologySummaryResponse:
    """Return aggregate psychology metrics for a user within a window."""

    store = BehaviourStore.from_env()
    if store is None:
        raise HTTPException(status_code=503, detail="Behaviour store not configured")

    summary = await asyncio.to_thread(
        store.fetch_psychology_summary,
        user_id,
        lookback_days=lookback_days,
    )

    return PsychologySummaryResponse(**summary)


@app.get(
    "/v1/users/{user_id}/psychology/cooldown",
    response_model=PsychologyCooldownResponse,
    tags=["psychology"],
)
async def psychology_cooldown_endpoint(
    user_id: str,
) -> PsychologyCooldownResponse:
    """Return the active psychology cooldown for a user if present."""

    store = BehaviourStore.from_env()
    if store is None:
        raise HTTPException(status_code=503, detail="Behaviour store not configured")

    cooldown = await asyncio.to_thread(store.get_active_cooldown, user_id)
    if not cooldown:
        raise HTTPException(status_code=404, detail="No active psychology cooldown")

    return PsychologyCooldownResponse(user_id=user_id, **cooldown)


@app.get(
    "/v1/users/{user_id}/psychology/scorecard",
    response_model=FinancialPsychologyScoreResponse,
    tags=["psychology"],
)
async def psychology_scorecard_endpoint(
    user_id: str,
    lookback_days: int = Query(30, ge=1, le=180, description="Days of behavioural data to include"),
) -> FinancialPsychologyScoreResponse:
    store = BehaviourStore.from_env()
    if store is None:
        raise HTTPException(status_code=503, detail="Behaviour store not configured")

    scorecard = await asyncio.to_thread(
        store.fetch_financial_psychology_score,
        user_id,
        lookback_days=lookback_days,
    )

    return FinancialPsychologyScoreResponse(**scorecard)


@app.get(
    "/v1/market/pulse",
    response_model=MarketPulseSnapshotResponse,
    tags=["market"],
)
async def market_pulse_endpoint(
    allow_cache: bool = Query(True, description="Use cached snapshot when available within 5 minutes"),
) -> MarketPulseSnapshotResponse:
    """Return the latest AI Market Pulse snapshot."""

    snapshot = await asyncio.to_thread(compute_market_pulse, allow_cache=allow_cache)
    return MarketPulseSnapshotResponse(**snapshot.as_dict())


@app.get(
    "/v1/users/{user_id}/behaviour/insights",
    response_model=BehaviourInsightsResponse,
    tags=["behaviour"],
)
async def behaviour_insights_endpoint(
    user_id: str,
    lookback_days: int = Query(30, ge=1, le=180, description="Days of behavioural data to include"),
) -> BehaviourInsightsResponse:
    """Return behavioural metrics with cohort benchmarks and mistake hotspots."""

    store = BehaviourStore.from_env()
    if store is None:
        raise HTTPException(status_code=503, detail="Behaviour store not configured")

    insights = await asyncio.to_thread(
        store.fetch_behaviour_insights,
        user_id,
        lookback_days=lookback_days,
    )

    return BehaviourInsightsResponse(**insights)


@app.get(
    "/v1/users/{user_id}/behaviour/profile",
    response_model=BehaviourProfileResponse,
    tags=["behaviour"],
)
async def behaviour_profile_endpoint(user_id: str) -> BehaviourProfileResponse:
    """Return the stored behaviour profile for the requested user."""

    store = BehaviourStore.from_env()
    if store is None:
        raise HTTPException(status_code=503, detail="Behaviour store not configured")

    profile = await asyncio.to_thread(store.fetch_profile, user_id)
    if profile is None:
        raise HTTPException(status_code=404, detail="Behaviour profile not found")

    return BehaviourProfileResponse(**profile)


@app.get(
    "/v1/users/{user_id}/coach/settings",
    response_model=CoachSettingsResponse,
    tags=["coach"],
)
async def coach_settings_get_endpoint(user_id: str) -> CoachSettingsResponse:
    store = BehaviourStore.from_env()
    if store is None:
        raise HTTPException(status_code=503, detail="Behaviour store not configured")

    settings = await asyncio.to_thread(store.get_coach_settings, user_id)
    return _build_coach_settings_response(user_id, settings)


@app.put(
    "/v1/users/{user_id}/coach/settings",
    response_model=CoachSettingsResponse,
    tags=["coach"],
)
async def coach_settings_update_endpoint(user_id: str, payload: CoachSettingsUpdateRequest) -> CoachSettingsResponse:
    store = BehaviourStore.from_env()
    if store is None:
        raise HTTPException(status_code=503, detail="Behaviour store not configured")

    existing = await asyncio.to_thread(store.get_coach_settings, user_id)
    persona_info = (existing or {}).get("persona") or {}
    follow_info = (existing or {}).get("follow_up") or {}

    persona_name = payload.persona if payload.persona is not None else persona_info.get("name")
    persona_tone = payload.tone if payload.tone is not None else persona_info.get("tone")
    persona_config = resolve_persona(persona_name, persona_tone)

    language = payload.language if payload.language is not None else persona_info.get("language") or persona_config.language
    traits_source = payload.traits if payload.traits is not None else persona_info.get("traits")
    traits_list = list(traits_source or persona_config.traits)

    follow_payload = payload.follow_up
    if follow_payload and follow_payload.enabled is not None:
        follow_enabled = follow_payload.enabled
    elif follow_payload and any(
        value is not None
        for value in (follow_payload.frequency, follow_payload.local_time, follow_payload.topics)
    ):
        follow_enabled = True
    else:
        follow_enabled = bool(follow_info.get("enabled"))

    if follow_payload and follow_payload.frequency is not None:
        follow_frequency = follow_payload.frequency
    else:
        follow_frequency = follow_info.get("frequency")

    if follow_payload and follow_payload.local_time is not None:
        follow_time = follow_payload.local_time
    else:
        follow_time = follow_info.get("time") or follow_info.get("local_time")

    if follow_payload and follow_payload.topics is not None:
        follow_topics = list(follow_payload.topics)
    else:
        follow_topics = list(follow_info.get("topics") or [])

    if not follow_enabled:
        follow_frequency = "none"
        follow_time = None
        follow_topics = []
    else:
        if not follow_frequency or follow_frequency.lower() == "none":
            follow_frequency = "daily"
        follow_topics = list(follow_topics or [])

    await asyncio.to_thread(
        store.upsert_coach_settings,
        user_id=user_id,
        persona=persona_config.name,
        tone=persona_config.tone,
        traits=traits_list,
        language=language,
        follow_up_enabled=follow_enabled,
        follow_up_frequency=follow_frequency,
        follow_up_time=follow_time,
        follow_up_topics=follow_topics,
    )

    updated = await asyncio.to_thread(store.get_coach_settings, user_id)
    return _build_coach_settings_response(user_id, updated)


@app.get(
    "/v1/coach/follow-ups/due",
    response_model=FollowUpDueResponse,
    tags=["coach"],
)
async def coach_follow_ups_due_endpoint(
    limit: int = Query(20, ge=1, le=200, description="Maximum number of due follow-ups to return"),
    before: Optional[str] = Query(
        None,
        description="Optional ISO8601 timestamp to bound the due window; defaults to current time",
    ),
) -> FollowUpDueResponse:
    store = BehaviourStore.from_env()
    if store is None:
        raise HTTPException(status_code=503, detail="Behaviour store not configured")

    records = await asyncio.to_thread(
        store.fetch_due_follow_ups,
        before=before,
        limit=limit,
    )
    items = [
        FollowUpItem(
            **{
                **record,
                "context": record.get("context") or {},
            }
        )
        for record in records
    ]
    return FollowUpDueResponse(items=items, fetched_at=datetime.now(tz=UTC).isoformat())


@app.post(
    "/v1/coach/follow-ups/{follow_up_id}/deliver",
    response_model=FollowUpItem,
    tags=["coach"],
)
async def coach_follow_up_deliver_endpoint(
    follow_up_id: int,
    payload: FollowUpDeliveryRequest,
) -> FollowUpItem:
    store = BehaviourStore.from_env()
    if store is None:
        raise HTTPException(status_code=503, detail="Behaviour store not configured")

    record = await asyncio.to_thread(store.get_follow_up_by_id, follow_up_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Follow-up not found")

    await asyncio.to_thread(
        store.mark_follow_up_sent,
        follow_up_id,
        delivered_at=payload.delivered_at,
    )

    updated = await asyncio.to_thread(store.get_follow_up_by_id, follow_up_id)
    if updated is None:
        raise HTTPException(status_code=404, detail="Follow-up not found after update")

    return FollowUpItem(
        **{
            **updated,
            "context": updated.get("context") or {},
        }
    )


@app.get(
    "/v1/users/{user_id}/conversation/history",
    response_model=ConversationHistoryResponse,
    tags=["chat"],
)
async def conversation_history_endpoint(
    user_id: str,
    limit: int = Query(10, ge=1, le=100, description="Max number of recent conversation envelopes to return"),
) -> ConversationHistoryResponse:
    """Return recent sanitized conversation envelopes for the requested user."""

    items = await asyncio.to_thread(
        fetch_conversation_history,
        user_id,
        limit=limit,
    )

    return ConversationHistoryResponse(user_id=user_id, items=items)


@app.get(
    "/v1/users/{user_id}/memory",
    response_model=ConversationMemoryResponse,
    tags=["chat"],
)
async def conversation_memory_endpoint(
    user_id: str,
    limit: int = Query(20, ge=1, le=200, description="Number of memory entries to return"),
) -> ConversationMemoryResponse:
    """Return aggregated conversation memory entries for a user."""

    store = BehaviourStore.from_env()
    if store is None:
        raise HTTPException(status_code=503, detail="Behaviour store not configured")

    memory = await asyncio.to_thread(
        store.fetch_conversation_memory,
        user_id,
        limit=limit,
    )

    return ConversationMemoryResponse(user_id=user_id, **memory)


@app.get(
    "/v1/analytics/trade-metrics",
    response_model=TradeMetricsListResponse,
    tags=["analytics"],
)
async def trade_metrics_endpoint(
    limit: int = Query(20, ge=1, le=200, description="Maximum number of trade metric records to return"),
    symbol: Optional[str] = Query(None, description="Filter by symbol (case-insensitive)"),
    timeframe: Optional[str] = Query(None, description="Filter by timeframe (case-insensitive)"),
) -> TradeMetricsListResponse:
    store_env = os.getenv("AI_FEATURE_STORE_PATH")
    if not store_env:
        raise HTTPException(status_code=503, detail="Feature store not configured")

    try:
        records = await asyncio.to_thread(
            list_trade_metrics,
            Path(store_env),
            limit=limit,
            symbol=symbol,
            timeframe=timeframe,
        )
    except FeatureStoreUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    items = [
        TradeMetricsEntry(
            dataset_id=record.dataset_id,
            source_path=record.source_path,
            symbol=record.symbol,
            timeframe=record.timeframe,
            run_label=record.run_label,
            trades_total=record.trades_total,
            wins=record.wins,
            losses=record.losses,
            win_rate=record.win_rate,
            avg_win=record.avg_win,
            avg_loss=record.avg_loss,
            expectancy=record.expectancy,
            avg_return_pct=record.avg_return_pct,
            net_return_pct=record.net_return_pct,
            hold_minutes_avg=record.hold_minutes_avg,
            ingested_at=record.ingested_at.astimezone(UTC).isoformat(),
            tags=record.tags,
        )
        for record in records
    ]

    return TradeMetricsListResponse(count=len(items), items=items)


@app.get(
    "/v1/analytics/indicator-leaderboard",
    response_model=IndicatorLeaderboardResponse,
    tags=["analytics"],
)
async def indicator_leaderboard_endpoint(
    per_group: int = Query(3, ge=1, le=10, description="Number of entries per symbol/timeframe bucket"),
    symbol: Optional[str] = Query(None, description="Filter by symbol (case-sensitive match)"),
    timeframe: Optional[str] = Query(None, description="Filter by timeframe (case-sensitive match)"),
    min_trades: int = Query(5, ge=0, le=10_000, description="Discard runs with fewer trades than this threshold"),
) -> IndicatorLeaderboardResponse:
    store_env = os.getenv("AI_FEATURE_STORE_PATH")
    if not store_env:
        raise HTTPException(status_code=503, detail="Feature store not configured")

    try:
        records = await asyncio.to_thread(
            list_indicator_leaderboard,
            Path(store_env),
            per_group=per_group,
            symbol=symbol,
            timeframe=timeframe,
            min_trades=min_trades,
        )
    except FeatureStoreUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    items = [
        IndicatorLeaderboardEntry(
            dataset_id=record.dataset_id,
            source_path=record.source_path,
            symbol=record.symbol,
            timeframe=record.timeframe,
            run_label=record.run_label,
            rank=record.rank,
            trades_total=record.trades_total,
            win_rate=record.win_rate,
            expectancy=record.expectancy,
            avg_return_pct=record.avg_return_pct,
            net_return_pct=record.net_return_pct,
            hold_minutes_avg=record.hold_minutes_avg,
            ingested_at=record.ingested_at.astimezone(UTC).isoformat(),
            tags=record.tags,
        )
        for record in records
    ]

    record_indicator_leaderboard_freshness(
        _compute_latest_age_seconds(
            (record.ingested_at.astimezone(UTC) if record.ingested_at.tzinfo else record.ingested_at.replace(tzinfo=UTC))
            for record in records
        )
    )

    return IndicatorLeaderboardResponse(count=len(items), per_group=per_group, items=items)


@app.get(
    "/v1/indicators/explore",
    response_model=IndicatorExplorerResponse,
    tags=["analytics"],
)
async def indicator_explorer_endpoint(
    category: Optional[str] = Query(None, description="Filter indicators by category"),
    availability: Optional[str] = Query(
        None,
        description="Filter by availability tier (stable, beta, experimental)",
    ),
    timeframe: Optional[str] = Query(None, description="Filter by default timeframe token (e.g., 1H, 4H)"),
    search: Optional[str] = Query(None, description="Full-text search query"),
    include_all_strategies: bool = Query(
        False,
        alias="includeAllStrategies",
        description="Include all strategies even when indicator filters exclude their components",
    ),
) -> IndicatorExplorerResponse:
    filters = CatalogFilters(
        category=category,
        availability=availability,
        timeframe=timeframe,
        search=search,
        include_all_strategies=include_all_strategies,
    )

    return await asyncio.to_thread(build_indicator_explorer_snapshot, filters)


@app.get(
    "/v1/catalog/indicators",
    response_model=List[IndicatorCatalogIndicator],
    tags=["analytics"],
)
async def catalog_indicators_endpoint(
    category: Optional[str] = Query(None, description="Filter indicators by category"),
    availability: Optional[str] = Query(
        None,
        description="Filter by availability tier (stable, beta, experimental)",
    ),
    timeframe: Optional[str] = Query(None, description="Filter by default timeframe token (e.g., 1H, 4H)"),
    search: Optional[str] = Query(None, description="Full-text search query"),
) -> List[IndicatorCatalogIndicator]:
    filters = CatalogFilters(
        category=category,
        availability=availability,
        timeframe=timeframe,
        search=search,
    )
    return await asyncio.to_thread(list_catalog_indicators, filters)


@app.get(
    "/v1/catalog/strategies",
    response_model=List[StrategyDefinitionSummary],
    tags=["analytics"],
)
async def catalog_strategies_endpoint(
    search: Optional[str] = Query(None, description="Full-text search query"),
    indicator: Optional[str] = Query(None, description="Only include strategies referencing this indicator id"),
    risk_level: Optional[str] = Query(None, description="Filter by risk level (low, medium, high)"),
) -> List[StrategyDefinitionSummary]:
    filters = CatalogFilters(search=search, include_all_strategies=True)
    indicator_ids = [indicator] if indicator else None
    return await asyncio.to_thread(
        list_catalog_strategies,
        filters,
        indicator_ids=indicator_ids,
        risk_level=risk_level,
    )


@app.post(
    "/v1/signals/execute",
    response_model=SignalExecutionResponsePayload,
    status_code=202,
    tags=["signals"],
)
async def execute_signal_endpoint(payload: SignalExecutionRequestPayload) -> SignalExecutionResponsePayload:
    try:
        job = await asyncio.to_thread(
            submit_signal_execution,
            indicator_id=payload.indicator_id,
            symbol=payload.symbol,
            timeframe=payload.timeframe,
            parameters=payload.parameters,
            conversation_id=payload.conversation_id,
            user_id=payload.user_id,
        )
    except SignalExecutionError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    return SignalExecutionResponsePayload(
        job_id=job.job_id,
        status=job.status,
        indicator_id=job.indicator_id,
        symbol=job.symbol,
        timeframe=job.timeframe,
        requested_at=job.requested_at.isoformat(),
        event_published=job.event_published,
        metadata=job.metadata,
    )


@app.post(
    "/v1/datasets/request",
    response_model=DatasetRequestResponse,
    status_code=202,
    tags=["datasets"],
)
async def request_dataset_endpoint(payload: DatasetRequestPayload) -> DatasetRequestResponse:
    try:
        result = await asyncio.to_thread(
            submit_dataset_request,
            provider=payload.provider,
            symbol=payload.symbol,
            timeframe=payload.timeframe,
            start=payload.start,
            end=payload.end,
            options=payload.options,
            conversation_id=payload.conversation_id,
            user_id=payload.user_id,
        )
    except DatasetRequestError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    return DatasetRequestResponse(
        request_id=result.request_id,
        acknowledged=result.event_published,
        event_published=result.event_published,
        provider=result.provider,
        symbol=result.symbol,
        timeframe=result.timeframe,
        start=result.start,
        end=result.end,
        metadata=result.metadata,
    )


@app.post(
    "/v1/backtests/request",
    response_model=BacktestRequestResponse,
    status_code=202,
    tags=["backtests"],
)
async def request_backtest_endpoint(payload: BacktestRequestPayload) -> BacktestRequestResponse:
    try:
        result = await asyncio.to_thread(
            submit_backtest_request,
            kind=payload.kind,
            symbol=payload.symbol,
            timeframe=payload.timeframe,
            dataset_path=payload.dataset_path,
            lookback=payload.lookback,
            options=payload.options,
            conversation_id=payload.conversation_id,
            user_id=payload.user_id,
        )
    except BacktestRequestError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    return BacktestRequestResponse(
        request_id=result.request_id,
        acknowledged=result.event_published,
        event_published=result.event_published,
        kind=result.kind,
        symbol=result.symbol,
        timeframe=result.timeframe,
        metadata=result.metadata,
    )


@app.get(
    "/v1/surfaces/dashboards/latest",
    response_model=DashboardSurfaceResponse,
    tags=["surfaces"],
)
async def latest_dashboard_surface_endpoint(
    symbol: Optional[str] = Query(None, description="Optional override for indicator combinations symbol"),
    timeframe: Optional[str] = Query(None, description="Optional override for indicator combinations timeframe"),
    top_n: int = Query(5, ge=1, le=10, description="Number of indicator combinations to return"),
    min_support: int = Query(10, ge=0, le=10_000, description="Minimum positive support threshold"),
    min_trades: int = Query(5, ge=0, le=100_000, description="Minimum trades when querying the feature store"),
) -> DashboardSurfaceResponse:
    try:
        surface = await asyncio.to_thread(
            build_dashboard_surface,
            dataset_id=None,
            symbol=symbol,
            timeframe=timeframe,
            top_n=top_n,
            min_support=min_support,
            min_trades=min_trades,
        )
    except SurfaceUnavailable as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    return _surface_to_response(surface)


@app.post(
    "/v1/strategy/preview",
    response_model=StrategyPreviewResponse,
    tags=["strategy"],
)
async def strategy_preview_endpoint(payload: StrategyPreviewRequest) -> StrategyPreviewResponse:
    blueprint = _build_strategy_blueprint_from_request(payload)

    combinations = get_indicator_combination_recommender().recommend(
        symbol=payload.symbol,
        timeframe=payload.timeframe,
        top_n=payload.top_n,
        min_support=payload.min_support,
    )

    meta_evaluation = get_meta_evaluator().evaluate(blueprint, combinations)
    explanations = get_explainability_engine().plan_explanations(blueprint, combinations)

    return StrategyPreviewResponse(
        blueprint=_blueprint_to_summary(blueprint),
        meta_evaluation=meta_evaluation,
        explanations=explanations,
        indicator_combinations=[combo.as_dict() for combo in combinations],
    )


@app.get(
    "/v1/surfaces/dashboards/{dataset_id}",
    response_model=DashboardSurfaceResponse,
    tags=["surfaces"],
)
async def dashboard_surface_endpoint(
    dataset_id: str,
    symbol: Optional[str] = Query(None, description="Optional override for indicator combinations symbol"),
    timeframe: Optional[str] = Query(None, description="Optional override for indicator combinations timeframe"),
    top_n: int = Query(5, ge=1, le=10, description="Number of indicator combinations to return"),
    min_support: int = Query(10, ge=0, le=10_000, description="Minimum positive support threshold"),
    min_trades: int = Query(5, ge=0, le=100_000, description="Minimum trades when querying the feature store"),
) -> DashboardSurfaceResponse:
    try:
        surface = await asyncio.to_thread(
            build_dashboard_surface,
            dataset_id=dataset_id,
            symbol=symbol,
            timeframe=timeframe,
            top_n=top_n,
            min_support=min_support,
            min_trades=min_trades,
        )
    except SurfaceUnavailable as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    return _surface_to_response(surface)


if __name__ == "__main__":  # pragma: no cover - convenience launcher
    try:
        import uvicorn  # type: ignore
    except ImportError as exc:  # pragma: no cover - CLI guard
        raise SystemExit("uvicorn must be installed to launch the API") from exc

    uvicorn.run("orchestrator.conversation.api:app", host="0.0.0.0", port=8000, reload=False)
