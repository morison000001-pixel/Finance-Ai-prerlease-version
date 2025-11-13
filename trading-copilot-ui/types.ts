export enum Sender {
  User = 'user',
  Bot = 'bot',
}

export enum PlanStatus {
  InProgress = 'In Progress',
  Success = 'Successful',
  Error = 'Error',
  Warning = 'Warning',
  Cooldown = 'Cooldown Blocked',
  Idle = 'Idle'
}

export interface PlanSummaryData {
  symbol: string;
  timeframe: string;
  strategy: string;
  outputs: string[];
}

export interface PsychologyAIData {
  score: number;
  level: string;
  biases: string[];
  recommendations: string[];
  cooldown: string;
}

export interface MarketAIData {
  marketPulse: string;
  taSweep: string;
  forecast: string;
  notes: string;
}

export interface FusionSignalData {
  score: number;
  posture: string;
  confidence: number;
}

export interface DownloadableFile {
  name: string;
  type: 'CSV' | 'Chart' | 'Report';
  url: string;
  mimeType?: string;
}

export interface MetricsData {
    title: string;
    value: string;
    trend: number[];
}

export interface BotResponseData {
  planStatus?: PlanStatus;
  planSummary?: PlanSummaryData;
  psychologyAI?: PsychologyAIData;
  marketAI?: MarketAIData;
  fusionSignal?: FusionSignalData;
  downloads?: DownloadableFile[];
  metrics?: MetricsData;
}

export type ChatProviderMode = 'mock' | 'llm' | 'backend';

export interface ChatCompletionRequest {
  conversationId: string;
  provider: ChatProviderMode;
  message: string;
  dryRun?: boolean;
  execute?: boolean;
  overrideCooldown?: boolean;
  persona?: string;
  tone?: string;
  followUpOptIn?: boolean;
  acceptDisclaimer?: boolean;
}

export interface ChatComplianceInfo {
  disclaimer?: string;
  acknowledgementRequired?: boolean;
  acknowledged?: boolean;
}

export interface ChatCompletionResponse {
  requestId: string;
  provider: ChatProviderMode;
  message: string;
  data?: BotResponseData;
  latencyMs?: number;
  cached?: boolean;
  warnings?: string[];
  errors?: string[];
  compliance?: ChatComplianceInfo;
}

export interface GuardrailAcknowledgeRequest {
  conversationId: string;
  acknowledged: boolean;
  timestamp: number;
}

export interface GuardrailAcknowledgeResponse {
  conversationId: string;
  acknowledged: boolean;
  acknowledgedAt: string;
}

export interface GuardrailOverrideRequest {
  conversationId: string;
  reason?: string;
}

export interface GuardrailOverrideResponse {
  conversationId: string;
  overrideId: string;
  status: 'accepted' | 'rejected' | 'pending';
  submittedAt: string;
  eventId?: string;
}

export interface GuardrailStatusResponse {
  conversationId: string;
  status: PlanStatus;
  acknowledged: boolean;
  cooldownActive: boolean;
  lastUpdated: string;
}

export interface ApiErrorPayload {
  statusCode: number;
  message: string;
  details?: string;
}

export type GuardrailAuditEventType =
  | 'signal_disclaimer_acknowledged'
  | 'signal_disclaimer_revoked'
  | 'guardrail_acknowledged'
  | 'guardrail_acknowledgement_revoked'
  | 'override_requested'
  | 'override_failed';

export interface GuardrailAuditEventRequest {
  conversationId: string;
  eventType: GuardrailAuditEventType;
  timestamp: number;
  payload?: Record<string, unknown>;
}

export interface GuardrailAuditEventResponse {
  eventId: string;
  accepted: boolean;
}

export interface GuardrailAuditEvent {
  eventId: string;
  conversationId: string;
  eventType: GuardrailAuditEventType;
  eventTimestamp: string;
  payload: Record<string, unknown>;
  receivedAt: string;
}

export interface GuardrailAuditHistoryResponse {
  conversationId: string;
  events: GuardrailAuditEvent[];
}


export interface Message {
  id: string;
  sender: Sender;
  text: string;
  timestamp: number;
  isProcessing?: boolean;
  data?: BotResponseData;
  latencyMs?: number;
  warnings?: string[];
  errors?: string[];
  compliance?: ChatComplianceInfo;
  cached?: boolean;
}

export interface Conversation {
    id: string;
    title: string;
    messages: Message[];
    timestamp: number;
    isPinned: boolean;
}

// --- New Types for Dashboards ---

export interface TimeSeriesDataPoint {
  timestamp: number;
  value: number;
}

export interface SignalOverlay {
  name: string;
  type: 'TA' | 'Psychology' | 'Fusion';
  data: TimeSeriesDataPoint[];
}

export interface GuardrailEvent {
  timestamp: number;
  description: string;
}

export interface TechnicalDashboardData {
  assetName: string;
  priceData: TimeSeriesDataPoint[];
  signals: SignalOverlay[];
  guardrailEvents: GuardrailEvent[];
}

export interface PsychologyLogEntry {
  timestamp: number;
  decision: string;
  scoreChange: number;
}

export interface PsychologyInsightsData {
  scoreHistory: TimeSeriesDataPoint[];
  decisionLog: PsychologyLogEntry[];
}

export type IndicatorAvailability = 'stable' | 'beta' | 'experimental';

export interface IndicatorDefinition {
  id: string;
  name: string;
  category: string;
  description: string;
  defaultTimeframes: string[];
  signalTypes: string[];
  tags: string[];
  availability: IndicatorAvailability;
  dataset?: string;
}

export interface StrategyPerformance {
  cagr: number;
  maxDrawdown: number;
  sharpe: number;
  sampleSize?: number;
  timeframe: string;
}

export interface StrategyDefinition {
  id: string;
  name: string;
  description: string;
  indicators: string[];
  targetMarket: string;
  riskLevel: 'low' | 'medium' | 'high';
  performance: StrategyPerformance;
  tags: string[];
}

export interface IndicatorExplorerSnapshot {
  updatedAt: string;
  datasetVersion?: string;
  indicators: IndicatorDefinition[];
  strategies: StrategyDefinition[];
}