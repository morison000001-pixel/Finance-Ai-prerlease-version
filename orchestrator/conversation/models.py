"""Pydantic models powering the conversational API."""
from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, ConfigDict


class ConversationRequest(BaseModel):
    user_id: str = Field(..., description="Unique identifier for the user/session")
    conversation_id: Optional[str] = Field(
        None,
        alias="conversationId",
        description="Opaque conversation identifier supplied by the chat UI",
    )
    message: str = Field(..., description="Raw natural-language prompt")
    execute: bool = Field(False, description="Run the resulting plan immediately")
    dry_run: bool = Field(False, description="Simulate execution without side effects")
    synthetic: bool = Field(False, description="Use synthetic data shortcuts where possible")
    override_cooldown: bool = Field(False, description="Force execution even if a cooldown is active")
    persona: Optional[str] = Field(None, description="Preferred coaching persona name")
    tone: Optional[str] = Field(None, description="Tone override for responses (e.g., calm, strict)")
    follow_up_opt_in: Optional[bool] = Field(
        None,
        description="Allow system-initiated follow-up messages; None preserves stored preference",
    )
    accept_signal_disclaimer: Optional[bool] = Field(
        None,
        description="Acknowledges the risk disclaimer when requesting signal execution",
    )

    model_config = ConfigDict(title="ConversationRequest", populate_by_name=True)


class ConversationResponse(BaseModel):
    envelope: Dict[str, Any]
    cached: bool = Field(False, description="Whether the response served cached artifacts")
    message_echo: Optional[str] = Field(None, description="Echo of the original message for tracing")

    model_config = ConfigDict(title="ConversationResponse", arbitrary_types_allowed=True)


class ConversationHistoryItem(BaseModel):
    request_id: Optional[str] = None
    logged_at: Optional[str] = None
    prompt: Optional[str] = None
    intent_name: Optional[str] = None
    intent_confidence: Optional[float] = None
    entities: Dict[str, Any] = Field(default_factory=dict)
    clarifications: List[Dict[str, Any]] = Field(default_factory=list)
    execution_status: Optional[str] = None
    sentiment_score: Optional[float] = None
    sentiment_label: Optional[str] = None
    psychology_score: Optional[float] = None
    psychology_level: Optional[str] = None
    market_pulse: Optional[Dict[str, Any]] = None
    behaviour_execution_rate: Optional[float] = None
    behaviour_failure_rate: Optional[float] = None
    warnings: List[Any] = Field(default_factory=list)
    errors: List[Any] = Field(default_factory=list)

    model_config = ConfigDict(title="ConversationHistoryItem")


class ConversationHistoryResponse(BaseModel):
    user_id: str
    items: List[ConversationHistoryItem] = Field(default_factory=list)

    model_config = ConfigDict(title="ConversationHistoryResponse")


class ConversationMemoryItem(BaseModel):
    logged_at: Optional[str] = None
    prompt: Optional[str] = None
    intent_name: Optional[str] = None
    sentiment_score: Optional[float] = None
    sentiment_label: Optional[str] = None
    psychology_level: Optional[str] = None
    accepted_recommendation: bool = False
    mood_label: Optional[str] = None

    model_config = ConfigDict(title="ConversationMemoryItem")


class ConversationMemoryOverview(BaseModel):
    total_entries: int = 0
    accepted_recommendations: int = 0
    mood_histogram: Dict[str, int] = Field(default_factory=dict)
    recent_mood: Optional[str] = None

    model_config = ConfigDict(title="ConversationMemoryOverview")


class ConversationMemoryResponse(BaseModel):
    user_id: str
    items: List[ConversationMemoryItem] = Field(default_factory=list)
    overview: ConversationMemoryOverview = Field(default_factory=ConversationMemoryOverview)

    model_config = ConfigDict(title="ConversationMemoryResponse")


class PsychologySentiment(BaseModel):
    score: float = Field(..., description="Blended sentiment score in range -1..1")
    label: str = Field(..., description="Sentiment label (NEGATIVE/NEUTRAL/POSITIVE)")


class PsychologyScoreCard(BaseModel):
    score: int = Field(..., description="Composite psychology score 0..100")
    level: str = Field(..., description="Qualitative bucket (STABLE/CAUTION/CRITICAL)")


class PsychologySnapshot(BaseModel):
    logged_at: str = Field(..., description="ISO8601 timestamp of snapshot")
    sentiment: PsychologySentiment
    psychology: PsychologyScoreCard
    bias_flags: List[Dict[str, Any]] = Field(default_factory=list)
    recommendations: List[Dict[str, Any]] = Field(default_factory=list)


class PsychologyHistoryResponse(BaseModel):
    user_id: str
    history: List[PsychologySnapshot] = Field(default_factory=list)

    model_config = ConfigDict(title="PsychologyHistoryResponse")


class PsychologySummary(BaseModel):
    user_id: str
    samples: int
    window_days: int = Field(..., ge=1)
    average_score: Optional[float] = None
    average_sentiment: Optional[float] = None
    latest_level: Optional[str] = None
    latest_logged_at: Optional[str] = None
    latest_score: Optional[float] = None
    latest_sentiment: Optional[float] = None
    score_delta: Optional[float] = None
    sentiment_delta: Optional[float] = None
    trend: Optional[str] = None
    bias_frequencies: Dict[str, int] = Field(default_factory=dict)
    recommendation_frequencies: Dict[str, int] = Field(default_factory=dict)


class PsychologySummaryResponse(PsychologySummary):
    model_config = ConfigDict(title="PsychologySummaryResponse")


class PsychologyCooldownResponse(BaseModel):
    user_id: str
    reason: Optional[str] = Field(None, description="Reason for the active cooldown")
    expires_at: str = Field(..., description="ISO8601 timestamp when the cooldown expires")

    model_config = ConfigDict(title="PsychologyCooldownResponse")


class FinancialPsychologyScoreResponse(BaseModel):
    user_id: str
    score: int = Field(..., ge=0, le=100, description="Composite financial psychology score")
    level: Optional[str] = Field(None, description="Qualitative level inferred from the score")
    trend: Optional[str] = Field(None, description="Recent trend label (IMPROVING/DETERIORATING/STABLE)")
    samples: int = Field(0, ge=0, description="Number of psychology snapshots considered")
    updated_at: Optional[str] = Field(None, description="Timestamp for the latest snapshot considered")
    dimensions: Dict[str, float] = Field(default_factory=dict, description="Dimension scores normalised to 0..1 range")
    bias_events: List[Dict[str, Any]] = Field(default_factory=list, description="Recent bias detections with severity details")

    model_config = ConfigDict(title="FinancialPsychologyScoreResponse")


class MarketPulseSnapshotResponse(BaseModel):
    timestamp: str = Field(..., description="ISO8601 timestamp of the market pulse snapshot")
    pulse: int = Field(..., ge=0, le=100, description="Composite fear/greed style index (0-100)")
    components: Dict[str, float] = Field(default_factory=dict, description="Component contribution scores")
    weights: Dict[str, float] = Field(default_factory=dict, description="Normalized component weights used when computing the pulse")
    sources: Dict[str, str] = Field(default_factory=dict, description="Source identifiers or file paths for each component input")
    freshness_seconds: int = Field(0, ge=0, description="Age of the snapshot in seconds when returned")

    model_config = ConfigDict(title="MarketPulseSnapshotResponse")


class GuardrailPlanStatus(str, Enum):
    IN_PROGRESS = "در حال انجام"
    SUCCESS = "موفق"
    ERROR = "خطا"
    WARNING = "هشدار"
    COOLDOWN = "بلاک کول‌داون"
    IDLE = "بیکار"


class GuardrailAcknowledgeRequest(BaseModel):
    conversation_id: str = Field(..., alias="conversationId", description="Conversation identifier scoped to the chat UI")
    acknowledged: bool = Field(..., description="Whether the guardrail disclaimer has been acknowledged")
    timestamp: int = Field(..., ge=0, description="Client-side timestamp in milliseconds when the acknowledgement occurred")

    model_config = ConfigDict(title="GuardrailAcknowledgeRequest", populate_by_name=True)


class GuardrailAcknowledgeResponse(BaseModel):
    conversation_id: str = Field(..., alias="conversationId")
    acknowledged: bool
    acknowledged_at: str = Field(..., alias="acknowledgedAt", description="ISO8601 timestamp when the acknowledgement was recorded")

    model_config = ConfigDict(title="GuardrailAcknowledgeResponse", populate_by_name=True)


class GuardrailOverrideRequest(BaseModel):
    conversation_id: str = Field(..., alias="conversationId", description="Conversation identifier scoped to the chat UI")
    reason: Optional[str] = Field(None, description="Optional rationale supplied by the client")

    model_config = ConfigDict(title="GuardrailOverrideRequest", populate_by_name=True)


class GuardrailOverrideResponse(BaseModel):
    conversation_id: str = Field(..., alias="conversationId")
    override_id: str = Field(..., alias="overrideId")
    status: str
    submitted_at: str = Field(..., alias="submittedAt")
    event_id: Optional[str] = Field(None, alias="eventId", description="Event identifier recorded in the guardrail audit trail")

    model_config = ConfigDict(title="GuardrailOverrideResponse", populate_by_name=True)


class GuardrailStatusResponse(BaseModel):
    conversation_id: str = Field(..., alias="conversationId")
    status: GuardrailPlanStatus
    acknowledged: bool
    cooldown_active: bool = Field(..., alias="cooldownActive")
    last_updated: str = Field(..., alias="lastUpdated")

    model_config = ConfigDict(title="GuardrailStatusResponse", populate_by_name=True)


class GuardrailAuditEventRequest(BaseModel):
    conversation_id: str = Field(..., alias="conversationId")
    event_type: str = Field(..., alias="eventType")
    timestamp: int = Field(..., ge=0, description="Client-side timestamp in milliseconds")
    payload: Optional[Dict[str, Any]] = Field(None, description="Optional metadata for the audit trail")

    model_config = ConfigDict(title="GuardrailAuditEventRequest", populate_by_name=True)


class GuardrailAuditEventResponse(BaseModel):
    event_id: str = Field(..., alias="eventId")
    accepted: bool

    model_config = ConfigDict(title="GuardrailAuditEventResponse", populate_by_name=True)


class GuardrailAuditEvent(BaseModel):
    event_id: str = Field(..., alias="eventId")
    conversation_id: str = Field(..., alias="conversationId")
    event_type: str = Field(..., alias="eventType")
    event_timestamp: str = Field(..., alias="eventTimestamp")
    payload: Dict[str, Any] = Field(default_factory=dict)
    received_at: str = Field(..., alias="receivedAt")

    model_config = ConfigDict(title="GuardrailAuditEvent", populate_by_name=True)


class GuardrailAuditHistoryResponse(BaseModel):
    conversation_id: str = Field(..., alias="conversationId")
    events: List[GuardrailAuditEvent] = Field(default_factory=list)

    model_config = ConfigDict(title="GuardrailAuditHistoryResponse", populate_by_name=True)


class GuardrailAuditCollectionResponse(BaseModel):
    conversation_id: Optional[str] = Field(None, alias="conversationId")
    events: List[GuardrailAuditEvent] = Field(default_factory=list)

    model_config = ConfigDict(title="GuardrailAuditCollectionResponse", populate_by_name=True)


class BehaviourMetrics(BaseModel):
    prompts_total: int = 0
    executions_total: int = 0
    executions_failed: int = 0
    execution_rate: Optional[float] = None
    failure_rate: Optional[float] = None


class BehaviourBenchmarks(BaseModel):
    users: int = 0
    execution_rate: Optional[float] = None
    failure_rate: Optional[float] = None
    execution_rate_delta: Optional[float] = None
    failure_rate_delta: Optional[float] = None


class BehaviourMistakeInsights(BaseModel):
    bias_counts: Dict[str, int] = Field(default_factory=dict)
    cohort_bias_counts: Dict[str, int] = Field(default_factory=dict)
    top_biases: List[Dict[str, Any]] = Field(default_factory=list)
    negative_sentiment_rate: Optional[float] = None
    cohort_negative_sentiment_rate: Optional[float] = None
    bias_heatmap: Dict[str, Dict[str, int]] = Field(default_factory=dict)
    cohort_bias_heatmap: Dict[str, Dict[str, int]] = Field(default_factory=dict)


class BehaviourInsightsResponse(BaseModel):
    user_id: str
    lookback_days: int
    metrics: BehaviourMetrics
    cohort: BehaviourBenchmarks
    mistakes: BehaviourMistakeInsights
    trends: Dict[str, Any] = Field(default_factory=dict)

    model_config = ConfigDict(title="BehaviourInsightsResponse")


class BehaviourProfileResponse(BaseModel):
    user_id: str
    prompts_total: int
    executions_total: int
    executions_failed: int
    last_prompt: Optional[str] = None
    last_plan_id: Optional[str] = None
    last_status: Optional[str] = None
    updated_at: Optional[str] = None

    model_config = ConfigDict(title="BehaviourProfileResponse")


class PersonaStyle(BaseModel):
    name: str = Field(..., description="Persona identifier (e.g., calm_coach)")
    tone: str = Field(..., description="Tone keyword (calm, strict, upbeat)")
    traits: List[str] = Field(default_factory=list, description="Descriptive traits to inform LLMS")
    language: Optional[str] = Field(None, description="Preferred reply language override")


class FollowUpSchedule(BaseModel):
    frequency: str = Field(..., description="Recurrence descriptor (daily, weekly, custom)")
    local_time: Optional[str] = Field(None, description="Preferred local-time trigger in HH:MM format")
    topics: List[str] = Field(default_factory=list, description="Focus areas for proactive follow-ups")


class StrategyIndicatorInput(BaseModel):
    id: str = Field(..., description="Indicator identifier as defined in the registry")
    params: Dict[str, Any] = Field(default_factory=dict, description="Optional parameter overrides")


class StrategyPreviewRequest(BaseModel):
    symbol: Optional[str] = Field(None, description="Symbol used to contextualise indicator combinations")
    timeframe: Optional[str] = Field(None, description="Timeframe to filter indicator combinations")
    description: Optional[str] = Field(None, description="Free-text strategy description to compile")
    indicators: Optional[List[StrategyIndicatorInput]] = Field(
        None,
        description="Explicit indicator specifications overriding the compiled description",
    )
    top_n: int = Field(5, ge=1, le=10, description="Number of indicator combinations to include")
    min_support: int = Field(10, ge=0, le=10_000, description="Minimum positive support threshold")


class StrategyIndicatorSummary(BaseModel):
    id: str
    params: Dict[str, Any]
    metadata: Dict[str, Any]


class StrategyBlueprintSummary(BaseModel):
    name: str
    description: Optional[str]
    indicators: List[StrategyIndicatorSummary]


class StrategyPreviewResponse(BaseModel):
    blueprint: StrategyBlueprintSummary
    meta_evaluation: Optional[Dict[str, Any]] = None
    explanations: Dict[str, Any] = Field(default_factory=dict)
    indicator_combinations: List[Dict[str, Any]] = Field(default_factory=list)

    model_config = ConfigDict(title="StrategyPreviewResponse")


class CoachSettingsResponse(BaseModel):
    user_id: str
    persona: PersonaStyle
    follow_up_enabled: bool = False
    follow_up_schedule: Optional[FollowUpSchedule] = None
    updated_at: Optional[str] = Field(None, description="ISO8601 timestamp of the last update")

    model_config = ConfigDict(title="CoachSettingsResponse")


class FollowUpSettingsUpdate(BaseModel):
    enabled: Optional[bool] = Field(None, description="Enable or disable proactive follow-ups")
    frequency: Optional[str] = Field(None, description="New recurrence descriptor when enabled")
    local_time: Optional[str] = Field(None, description="Local time trigger in HH:MM format")
    topics: Optional[List[str]] = Field(None, description="Override focus topics for follow-ups")


class CoachSettingsUpdateRequest(BaseModel):
    persona: Optional[str] = Field(None, description="Persona identifier to adopt")
    tone: Optional[str] = Field(None, description="Tone override for the persona")
    language: Optional[str] = Field(None, description="Preferred language override")
    traits: Optional[List[str]] = Field(None, description="Explicit trait overrides for the persona")
    follow_up: Optional[FollowUpSettingsUpdate] = Field(
        None,
        description="Follow-up scheduling preferences",
    )

    model_config = ConfigDict(title="CoachSettingsUpdateRequest")


class FollowUpItem(BaseModel):
    id: int
    user_id: str
    status: str
    scheduled_at: str
    template: str
    context: Dict[str, Any] = Field(default_factory=dict)
    created_at: str
    delivered_at: Optional[str] = None

    model_config = ConfigDict(title="FollowUpItem")


class FollowUpDueResponse(BaseModel):
    items: List[FollowUpItem] = Field(default_factory=list)
    fetched_at: str

    model_config = ConfigDict(title="FollowUpDueResponse")


class FollowUpDeliveryRequest(BaseModel):
    delivered_at: Optional[str] = Field(None, description="Override delivery timestamp in ISO8601 format")

    model_config = ConfigDict(title="FollowUpDeliveryRequest")


class TradeMetricsEntry(BaseModel):
    dataset_id: str
    source_path: str
    symbol: Optional[str] = None
    timeframe: Optional[str] = None
    run_label: Optional[str] = None
    trades_total: int
    wins: int
    losses: int
    win_rate: float
    avg_win: float
    avg_loss: float
    expectancy: float
    avg_return_pct: float
    net_return_pct: Optional[float] = None
    hold_minutes_avg: Optional[float] = None
    ingested_at: str
    tags: Dict[str, str] = Field(default_factory=dict)

    model_config = ConfigDict(title="TradeMetricsEntry")


class TradeMetricsListResponse(BaseModel):
    count: int
    items: List[TradeMetricsEntry] = Field(default_factory=list)

    model_config = ConfigDict(title="TradeMetricsListResponse")


class IndicatorLeaderboardEntry(BaseModel):
    symbol: str
    timeframe: str
    dataset_id: str
    source_path: str
    run_label: Optional[str] = None
    rank: int = Field(..., ge=1)
    trades_total: int = Field(..., ge=0)
    win_rate: float
    expectancy: float
    avg_return_pct: float
    net_return_pct: Optional[float] = None
    hold_minutes_avg: Optional[float] = None
    ingested_at: str
    tags: Dict[str, str] = Field(default_factory=dict)

    model_config = ConfigDict(title="IndicatorLeaderboardEntry")


class IndicatorLeaderboardResponse(BaseModel):
    count: int
    per_group: int
    items: List[IndicatorLeaderboardEntry] = Field(default_factory=list)

    model_config = ConfigDict(title="IndicatorLeaderboardResponse")


class IndicatorAvailability(str, Enum):
    STABLE = "stable"
    BETA = "beta"
    EXPERIMENTAL = "experimental"


class IndicatorCatalogIndicator(BaseModel):
    id: str
    name: str
    category: Optional[str] = None
    description: Optional[str] = None
    default_timeframes: List[str] = Field(default_factory=list, alias="defaultTimeframes")
    signal_types: List[str] = Field(default_factory=list, alias="signalTypes")
    tags: List[str] = Field(default_factory=list)
    availability: IndicatorAvailability
    dataset: Optional[str] = None

    model_config = ConfigDict(title="IndicatorCatalogIndicator", populate_by_name=True)


class StrategyPerformanceSummary(BaseModel):
    cagr: float
    max_drawdown: float = Field(..., alias="maxDrawdown")
    sharpe: float
    sample_size: Optional[int] = Field(None, alias="sampleSize")
    timeframe: str

    model_config = ConfigDict(title="StrategyPerformanceSummary", populate_by_name=True)


class StrategyDefinitionSummary(BaseModel):
    id: str
    name: str
    description: Optional[str] = None
    indicators: List[str] = Field(default_factory=list)
    target_market: Optional[str] = Field(None, alias="targetMarket")
    risk_level: Optional[str] = Field(None, alias="riskLevel")
    performance: StrategyPerformanceSummary
    tags: List[str] = Field(default_factory=list)

    model_config = ConfigDict(title="StrategyDefinitionSummary", populate_by_name=True)


class IndicatorExplorerResponse(BaseModel):
    updated_at: str = Field(..., alias="updatedAt")
    dataset_version: Optional[str] = Field(None, alias="datasetVersion")
    indicators: List[IndicatorCatalogIndicator] = Field(default_factory=list)
    strategies: List[StrategyDefinitionSummary] = Field(default_factory=list)

    model_config = ConfigDict(title="IndicatorExplorerResponse", populate_by_name=True)


class SignalExecutionRequestPayload(BaseModel):
    indicator_id: str = Field(..., alias="indicatorId")
    symbol: str
    timeframe: str
    parameters: Dict[str, Any] = Field(default_factory=dict)
    conversation_id: Optional[str] = Field(None, alias="conversationId")
    user_id: Optional[str] = Field(None, alias="userId")

    model_config = ConfigDict(title="SignalExecutionRequestPayload", populate_by_name=True)


class SignalExecutionResponsePayload(BaseModel):
    job_id: str = Field(..., alias="jobId")
    status: str
    indicator_id: str = Field(..., alias="indicatorId")
    symbol: str
    timeframe: str
    requested_at: str = Field(..., alias="requestedAt")
    event_published: bool = Field(..., alias="eventPublished")
    metadata: Dict[str, Any] = Field(default_factory=dict)

    model_config = ConfigDict(title="SignalExecutionResponsePayload", populate_by_name=True)


class DatasetProvider(str, Enum):
    BINANCE = "binance"
    ALPHAVANTAGE = "alpha_vantage"


class DatasetRequestPayload(BaseModel):
    provider: DatasetProvider
    symbol: str
    timeframe: str
    start: str
    end: str
    options: Dict[str, Any] = Field(default_factory=dict)
    conversation_id: Optional[str] = Field(None, alias="conversationId")
    user_id: Optional[str] = Field(None, alias="userId")

    model_config = ConfigDict(title="DatasetRequestPayload", populate_by_name=True)


class DatasetRequestResponse(BaseModel):
    request_id: str = Field(..., alias="requestId")
    acknowledged: bool
    event_published: bool = Field(..., alias="eventPublished")
    provider: DatasetProvider
    symbol: str
    timeframe: str
    start: str
    end: str
    metadata: Dict[str, Any] = Field(default_factory=dict)

    model_config = ConfigDict(title="DatasetRequestResponse", populate_by_name=True)


class BacktestKind(str, Enum):
    SOLANA_SCALPER = "solana_scalper"
    SOLANA_REVERSAL = "solana_reversal"
    LONG_HORIZON = "long_horizon"


class BacktestRequestPayload(BaseModel):
    kind: BacktestKind
    symbol: str
    timeframe: str
    dataset_path: Optional[str] = Field(None, alias="datasetPath")
    lookback: Optional[str] = None
    options: Dict[str, Any] = Field(default_factory=dict)
    conversation_id: Optional[str] = Field(None, alias="conversationId")
    user_id: Optional[str] = Field(None, alias="userId")

    model_config = ConfigDict(title="BacktestRequestPayload", populate_by_name=True)


class BacktestRequestResponse(BaseModel):
    request_id: str = Field(..., alias="requestId")
    acknowledged: bool
    event_published: bool = Field(..., alias="eventPublished")
    kind: BacktestKind
    symbol: str
    timeframe: str
    metadata: Dict[str, Any] = Field(default_factory=dict)

    model_config = ConfigDict(title="BacktestRequestResponse", populate_by_name=True)


class DashboardSurfaceResponse(BaseModel):
    dataset_id: str
    dataset: Dict[str, Any]
    summary: Optional[Dict[str, Any]] = None
    signals: Optional[Dict[str, Any]] = None
    indicator_stats: Optional[Dict[str, Any]] = None
    indicator_combinations: List[Dict[str, Any]] = Field(default_factory=list)
    explanations: Optional[Dict[str, Any]] = None
    feature_store: Dict[str, Any] = Field(default_factory=dict)
    meta: Dict[str, Any] = Field(default_factory=dict)
    errors: List[str] = Field(default_factory=list)

    model_config = ConfigDict(title="DashboardSurfaceResponse")