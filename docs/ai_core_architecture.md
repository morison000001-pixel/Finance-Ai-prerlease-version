# Finance-AI Conversational Intelligence Core

_Revision: 2025-10-19_

## 1. Design Goals

- **Single conversational surface** that wraps every AI capability inside the existing prompt orchestrator and exposes it through a multilingual chat interface.
- **Progressive enhancements** that reuse the current backtesting, ML filtering, data exports, and dashboard artifacts instead of rebuilding from scratch.
- **User-centric intelligence** combining personal trading behaviour, cohort benchmarks, on-chain/network signals, and global sentiment into explainable guidance.
- **Operational reliability** with modular services that can evolve independently (model retraining, data ingestion, conversation memory, analytics).
- **Compliance by design** so guardrails, cooldowns, and disclaimers can block execution until the user explicitly acknowledges the surfaced risk.
- **Resource efficiency** through lazy loading and lightweight code paths so services activate heavy jobs only when the chat flow actually needs them.

## 2. Existing Assets to Reuse

| Capability | Location | Reuse Notes |
|------------|----------|-------------|
| Prompt planner + executor | `orchestrator/cli.py`, `plan_builder.py`, `executor.py` | Extend to handle chat-driven intents, session memory, and downstream AI cores. |
| Artifact rotation + logging | `ta4jexamples/solana/ArtifactRotation.java`, `orchestrator/audit.py` | Reuse for new data pipelines and audit trails. |

## 3. High-Level Architecture

```
User Chat  ──► Conversation API (FastAPI) ──► Orchestrator Gateway ──► Event Bus
                                         │                           │
                                         │                           ├─► Behaviour Analytics Service
                                         │                           │
                                         │                           ├─► Psychology Engine
                                         │                           │
                                         │                           ├─► Market Intelligence Service
                                         │                           │
                                         │                           └─► Portfolio & Strategy Service
                                         │
                                         └─► Artifact Store / Memory Graph
```

1. **Conversation API**: single HTTP/WebSocket endpoint wrapping the orchestrator. Manages sessions, persona preferences, mood signals, conversational memory, and compliance prompts.
    - **Intent intelligence**: an LLM-backed router (configurable via `AI_INTENT_LLM_*` env vars) classifies prompts with guardrails, while the legacy heuristic router remains the safety net when the model is offline.
  - **Compliance hooks**: returns `compliance` metadata (`disclaimer`, `acknowledgementRequired`, `acknowledged`) in every chat envelope so UI clients can force acknowledgement before execution.
    Frontend clients record every disclaimer acknowledgement and guardrail override through `/audit/guardrail-event` so the orchestrator audit log stays complete, while ops tooling can retrieve filtered trails via `GET /guardrail/audit/acknowledgements` and `GET /guardrail/audit/overrides`.
  - **Operational metrics**: Prometheus counters/histograms capture HTTP request volume + latency per route, while gauges track guardrail audit freshness and indicator leaderboard staleness for Grafana alerting.
2. **Orchestrator Gateway**: existing planner now with chat-specific intents (`Conversation`, `InsightRequest`, `StrategyExplain`, `MoodCheck`). Routes jobs to the specialised services through an internal event bus or async task queue (Redis Streams / RabbitMQ – the current implementation ships with Redis Streams via `orchestrator/event_bus.py`).
3. **Specialised Services** (stateless workers orchestrated via tasks):
   - **Behaviour Analytics Service**
   - **Psychology Engine**
   - **Market Intelligence Service**
   - **Portfolio & Strategy Service**
4. **Artifact Store / Memory Graph**: persists user features, conversation snippets, emotional tags, market snapshots, and generated recommendations. Implementable on PostgreSQL + pgvector or Neo4j.

### 3.1 Lazy Loading & Lightweight Execution Principles
- **Lightweight coding guidelines**: prefer pure functions, dataclasses, and Pydantic models; avoid heavy frameworks unless necessary; wrap optional ML models behind feature flags to load weights lazily.

## 4. Data Domains & Pipelines

- **Feature Store**:
  - Rolling metrics: win rate, expectancy, hold duration, stop-loss deviation.
  - Mistake taxonomy (overtrading, emotional entries) flagged by rule-based and ML detectors.
- **Conversation access**: the orchestrator now attaches behavioural insights (`artifacts.behaviour.insights`) per prompt and exposes them via `GET /v1/users/{user_id}/behaviour/insights` with cohort benchmarks and top mistake/bias hotspots.
- **Insight enrichment**: severity heatmaps and short-term trends (score/sentiment deltas) are computed from psychology snapshots so dashboards can highlight momentum shifts and high-risk biases.

- **Processing**:
  - Fine-tune sentiment + emotion classifier (Persian/English) using transformer via HuggingFace + FastText features.
  - Bias detection: gradient boosted models trained on labelled mistakes (FOMO, revenge trading, etc.).
- **Data Products**:
  - `FinancialPsychologyScore` (0–100) with subdimensions (discipline, emotional stability, bias variance).
  - `BiasEvent` log for historical tracking and behavioural reminders.

- **Pipeline**:
  - New service `market_data/pulse_ingest.py` schedules fetches, normalises to time-series DB (TimescaleDB or Influx).
  - Sentiment scoring per news item using 3-stage model (sentiment, source weight, historical impact) to compute `NewsImpactScore`.
  - AI Market Pulse = weighted blend of on-chain flows, internal user positioning, and aggregated sentiment. Output stored hourly.
- **Runtime wiring**:
  - `market_data/pulse_ingest.py` hydrates artefacts consumed by the conversation API (`news_feed.json`, `onchain_heat.txt`, `whale_heat.txt`).
  - Environment keys: `AI_NEWS_FEED_PATH`, `AI_ONCHAIN_HEAT_PATH`, `AI_WHALE_HEAT_PATH`, `AI_MARKET_PULSE_*_WEIGHT` (optional overrides for component weights).
- **Outputs**: `MarketPulseSnapshot`, `WhaleSignal`, `AnaloguesReport` (historical pattern matches).

- **Processing**:
  - Goal-based engine selects persona (Conservative/Balanced/Aggressive) per user.
  - Strategy recommendation pipeline calling existing indicator explorer, plus meta-model ranking once Phase 2 meta-evaluator is live.
- **Outputs**: `StrategyProposal`, `PortfolioAdjustment`, `RiskAlert`.

The conversation API now exposes dedicated endpoints for these artefacts:

- `GET /v1/market/pulse` returns the latest snapshot including component weights, freshness metadata, and source diagnostics. Configure cache behaviour via `AI_MARKET_PULSE_CACHE_PATH` and `AI_MARKET_PULSE_CACHE_TTL_MINUTES`.
- `GET /v1/users/{id}/psychology/scorecard` aggregates the Financial Psychology Score, dimension breakdowns, and recent bias detections.
- `POST /v1/strategy/preview` compiles a textual description (or explicit indicator list) into a blueprint, attaches meta-evaluation insights, indicator combinations, and explainability payloads so clients can preview strategies without executing full plans.

## 5. Conversational Workflow

1. **Session bootstrap**: chat client sends user ID + persona preference → Conversation API fetches profile + last memory snapshot.
2. **Intent parsing**: orchestrator’s `intent_router` extended with new intents (`CoachCheckIn`, `MoodReport`, `StrategyRequest`, `DailyReview`).
3. **Compliance negotiation**: if guardrail or policy services demand acknowledgement, the orchestrator injects a `compliance` block and sets `execute=false` until the user signals their approval (captured via `acceptDisclaimer` flag in follow-up requests).
4. **Task dispatch**: plan builder generates composite plan (e.g., fetch behaviour profile, compute market pulse, run portfolio update). Jobs enqueued on bus.
5. **Response aggregation**: specialized services emit artifacts; orchestrator composes response envelope with tiles (text, charts, scores) referencing stored datasets via HTTP façade.
6. **Memory update**: conversation outcome appended to memory store, including sentiment labels and whether advice was accepted.
7. **History retrieval**: `/v1/users/{user_id}/conversation/history` tails the audit log to surface recent intents, sentiment, and behaviour metrics for chat clients.
8. **Memory snapshots**: `/v1/users/{user_id}/memory` aggregates mood labels, accepted recommendations, and recent prompts to support persona & coaching flows.
9. **Cooldown visibility**: `/v1/users/{user_id}/psychology/cooldown` surfaces active cooldown timers so chat clients can nudge or block high-risk execution attempts.
10. **Behaviour profile**: `/v1/users/{user_id}/behaviour/profile` returns rolling counts, last prompt metadata, and execution stats for dashboards.

### 5.1 Compliance & Guardrail UX Contract
- UI renders a blocking banner when `compliance.acknowledgementRequired` is true; “Execute” actions are disabled until the user submits a follow-up with `acceptDisclaimer=true`.
- Guardrail card displays status, cooldown, and override state; backend must echo acknowledgement state so the client can stay in sync after page reloads.
- All compliance banners and overrides must be persisted to the audit log for legal traceability.

## 6. Service Responsibilities

| Service | Key Functions | Tech Stack |
|---------|---------------|------------|
| Conversation API | WebSocket/REST, auth, persona config, rate limiting | FastAPI, Redis, JWT |
| Behaviour Analytics | Trade ingestion, risk metrics, benchmarks, mistake detection | Python (Pydantic), Pandas, DuckDB/PostgreSQL |
| Psychology Engine | Emotion detection, bias scoring, cooldown orchestration | Python, HuggingFace transformers, spaCy |
| Market Intelligence | External data ingestion, AI Market Pulse, whale tracking | Python, Prefect/Airflow, TimescaleDB |
| Portfolio & Strategy | Goal-based planning, indicator selection, portfolio rebalance | Python + existing orchestrator modules |
| Event Bus | Async job distribution | Redis Streams (default) / RabbitMQ |
| Memory Store | Conversation context, scores, features | PostgreSQL + pgvector (current) / Neo4j (future option) |

## 7. Data Contracts

### 7.1 `BehaviourProfile`
```
{
  "user_id": "string",
  "updated_at": "datetime",
  "risk_score": 0.0-1.0,
  "win_rate": 0-1,
  "avg_rr": float,
  "mistakes": [
    {"type": "OVERTRADING", "frequency": "weekly", "last_seen": "datetime"},
    ...
  ],
  "benchmark": {
    "cohort": "1h_scalpers",
    "win_rate_delta": -0.07,
    "exposure_percentile": 0.82
  }
}
```

### 7.2 `FinancialPsychologyScore`
```
{
  "user_id": "string",
  "score": 73,
  "dimensions": {
    "discipline": 0.68,
    "emotional_resilience": 0.72,
    "bias_variance": 0.41
  },
  "bias_events": [ {"bias": "FOMO", "severity": "HIGH", "context": "chat", "timestamp": "datetime"} ]
}
```

### 7.3 `MarketPulseSnapshot`
```
{
  "timestamp": "datetime",
  "pulse": 64,  // 0=fear, 100=greed
  "components": {
    "on_chain_flow": 0.58,
    "user_flow": 0.71,
    "news_sentiment": 0.42,
    "whale_divergence": 0.65
  },
  "news_signal": [
    {"headline": "string", "impact": 0.83, "source_weight": 0.72, "sentiment": -0.3}
  ]
}
```

### 7.4 `ConversationReply`
```
{
  "messages": [
    {"type": "text", "content": "string"},
    {"type": "metric", "label": "AI Market Pulse", "value": 64},
    {"type": "chart", "url": "https://.../charts/..."}
  ],
  "actions": [
    {"label": "Apply Balanced Plan", "intent": "ExecuteStrategy", "payload": {...}}
  ],
  "memory_updates": {
    "mood": "CONFIDENT",
    "accepted_recommendation": true
  }
}
```

## 8. Roadmap Alignment

- **Phase 6 (Core Financial AI Engine)** → Behaviour Analytics + Market Pulse pipelines.
- **Phase 7 (AI Companion)** → Conversation API + persona system + mood detection.
- **Phase 8 (Psychology Intelligence)** → Bias detection models + cooldown automation.
- **Phase 9 (Market Intelligence)** → External data ingestion, whale analysis, news fusion.
- Existing Phase 2 meta-evaluator will slot into Portfolio & Strategy service for ranking strategy proposals.

## 9. Implementation Sequencing

1. **Foundation Sprint**
   - Stand up conversation API stub reusing orchestrator CLI (Phase 3 existing code).
   - Add Redis Streams and base schemas (`BehaviourProfile`, `ConversationReply`).
   - Instrument orchestrator audits to publish structured events.

2. **Behaviour & Market MVP**
   - Build trade ingestion job + feature store (DuckDB prototype).
   - Implement AI Market Pulse v0 (news sentiment + user flow only).
   - Return basic behaviour summary + pulse card in chat replies.

3. **Psychology Kernel**
   - Integrate multilingual sentiment classifier & bias heuristic rules.
   - Launch Financial Psychology Score with weekly summary card.

4. **Strategy & Portfolio Enhancements**
   - Hook indicator explorer + risk scoring to provide personalised strategies.
   - Add acceptance/feedback loop to update user model.

5. **Advanced Fusion**
6. **Compliance Hardening & QA**
  - Integrate frontend acceptance telemetry with backend audit store and policy engine.
  - Extend Vitest suites (`components/__tests__/ChatInterface.test.tsx`) and CI workflow (`.github/workflows/frontend-ci.yml`) to assert compliance banners render for orchestrator-driven disclaimers.
  - Automate `npm audit --audit-level=high` and bundle-size drift checks once the analyzer lands.
   - Incorporate Glassnode metrics, whale tracking, and meta-model predictors.
   - Enable real-time coach interventions and persona tuning.

## 10. Open Questions

- **Latency budget**: define SLA for end-to-end chat roundtrip (<3s ideal). Need caching of heavy analytics.
- **Data retention**: regulatory requirements for storing emotional/psychological data.
- **Consent & transparency**: UI design must disclose behavioural profiling and offer opt-out toggles.
- **Model governance**: decide on experiment tracking (MLflow vs. Weights&Biases) and approval workflow.

---

This document serves as the canonical blueprint for implementing the conversational AI core while leveraging existing Finance-AI assets. Subsequent ADRs will document key decisions (event bus evolution beyond the current Redis Streams adapter, memory store governance for the new PostgreSQL+pgvector layer, and model architecture specifics).
