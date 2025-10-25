# Project Roadmap – Finance-AI

## Vision
Build a prompt-driven copilot for digital-asset markets that can:
- Understand trader intents expressed in natural language.
- Translate narrative strategy descriptions into executable, indicator-rich rule sets.
- Orchestrate backtests, live signal generation, and portfolio recommendations across any Binance spot pair.
- Explain results transparently with verifiable data, charts, model insights, and indicator rationale.
- Learn and adapt as new indicators, strategies, assets, and risk constraints are introduced.

## Guiding Principles
- **Evidence first** – every recommendation must link back to quantitative results.
- **Modular services** – keep backtesting, ML inference, and prompt handling loosely coupled.
- **Explainability** – surface model rationales, indicator context, and validation artifacts for every recommendation.
- **Breadth** – support the full indicator catalogue and unlimited spot symbols (constrained only by upstream exchange coverage).
- **Safety rails** – cap resource usage, validate inputs, and surface risk disclosures.

## Current Snapshot (Q4 2025)
- ✅ Segmented five-year backtests (baseline RSI + indicator templates) with Maven exec runner.
- ✅ Exported ML-ready trade datasets for each historical window.
- ✅ Refreshed XGBoost-based trade filter (`ml/models/solana_scalper_xgb.json`).
- ✅ ML filter auto-enabled by default in scalper runner.
- ✅ Prompt orchestrator now executes multi-symbol prompts via live Binance data with caching (`market-data/<SYMBOL>/<TF>`).
- ✅ First non-SOL end-to-end run (BTCUSDT, 1h, 90d) captured with saved response envelope + chart/trade artifacts.
- ✅ Synthetic dataset generator produces symbol-aware profiles for fast smoke tests.
- ⚠️ Historical gap before 2020-08 due to upstream CSV limits.
- ⚠️ ML PR-curve integration needs validation (negative area observed).
- ⚠️ Chart overlays pending; CSV export with entries/exits now available for plotting.
- ⚠️ Indicator performance matrix and combination ranking pending (per symbol/timeframe).
- ⚠️ Prompt orchestrator currently rule-based; upgrade path to LLM planned (LLM router prototype running behind feature flag).
- ⚠️ Strategy text-to-rule compilation pipeline pending (maps user narrative into indicator parameters + logic).
- ⚠️ Backtest exporters emit warnings when duplicate artifact filenames already exist (needs rotation/overwrite policy).

## Phased Roadmap

### Phase 1 – Core Data, Indicators & Backtesting (In Progress → Wrap Up)
**Goals**
- Normalize multi-year OHLCV datasets per symbol.
- Support parameterized strategy execution (full indicator library and saved templates).
- Automate reporting (win rate, expectancy, drawdown, trade stats, indicator hit-rate summaries).

**Key Deliverables**
- [x] Data segmentation scripts & storage layout (`solana-datasets/`).
- [x] Maven runners with four consecutive yearly backtests.
- [x] Multi-asset kline fetcher with cache metadata + reuse across orchestrated runs.
  - [x] Indicator catalogue ingestion (ADX, MACD, Bollinger, Ichimoku, etc.) with shared configuration schema. *(Implemented via `indicator_registry.yaml` + loader)*
  - [x] Source <2020 history (Binance bulk downloads or Alt datasets). *(Use `BinanceMonthlyArchiveDownloader` + merged archives for SOL/USDT and other symbols)*
- [x] Generate chart overlays (PNG/SVG) per backtest with plotted entries/exits (CSV signal export ready).
- [x] Indicator leaderboard per symbol/timeframe (win-rate, expectancy, stability metrics).

### Phase 2 – Machine Learning Enhancements (Active)
**Goals**
- Maintain a vetted classifier library for trade filtering, indicator ranking, and signal scoring.
- Enable ensemble experimentation and automated validation metrics.
- Learn optimal indicator combinations per symbol/timeframe (meta-modeling over indicator performance features).

**Key Deliverables**
- [x] XGBoost retrain on expanded dataset (current model at 61% accuracy, ROC AUC ≈ 0.63).
- [x] Diagnose PR-curve anomaly; ensure monotonic interpolation + proper evaluation report.
- [x] Add complementary sequence/lag model (TCN or LightGBM) for cross-asset prompts.
- [x] Indicator-combination recommender (learns top-k mixes per asset from historical runs). *(Implemented via `ml/insights.py` and wired into plan metadata – 2025-10-16)*
- [x] Log feature importance & SHAP-style explanations for generated signals and indicator selections. *(Plan builder + ML service runner now emit explanations using `ml/insights.ExplainabilityEngine` – 2025-10-16)*
- [x] Meta-evaluator that scores strategy candidates before execution (fast triage of prompt-derived strategies). *(`MetaEvaluator` summarises readiness in plan metadata – 2025-10-16)*

### Phase 3 – Prompt-to-Execution Orchestration (Active)
**Goals**
- Translate natural-language prompts into structured tasks and executable strategy blueprints.
- Compose backtest or signal jobs via internal APIs and return structured outputs.
- Support multi-timeframe and multi-indicator plans, ranking outcomes by effectiveness.

**Key Deliverables**
- [x] Intent router (initial rule-based prototype) mapping prompts to `Backtest`, `Signal`, `Scan`, `Hold-Advice` actions.
- [x] Task executor service wrapping existing CLI/Maven runners (prototype via `orchestrator.executor`).
- [x] Unified schema for responses (JSON with metrics, confidence, asset references).
- [x] Audit trail storage (prompt, parameters, results, timestamps).
- [x] Multi-timeframe plan management (aggregate cross-resolution requests, normalize exporters).
  - [x] Strategy compiler translating textual narratives into indicator stacks + parameter sets.
  - [x] Indicator search space explorer (scores catalogue for the requested asset/timeframe and suggests top mixes).
- [x] LLM/agentic intent router with validation + fallback heuristics. *(Iterative retry & schema validation via `IntentRouterLLM` – 2025-10-19)*

### Phase 4 – User Experience & Visualization (In Progress)
**Goals**
- Present results in dashboards and charts so users can verify trades visually.
- Offer downloadable artifacts for deeper analysis.
- Highlight best-performing indicators/timeframes and summarize strategy logic in human-readable form.

**Key Deliverables**
- [x] Interactive web UI or notebook widget showing candle charts with trade markers. _(Dash-based dashboard at `ui/solana_dashboard.py`)_
- [x] Signal cards with entry/exit levels, confidence, indicator set, and rationale summaries.
- [x] Lightweight HTTP façade exposing chart & trade artifacts for orchestrator embedding. _(FastAPI app at `ui/http_facade.py`)_
- [x] Portfolio opportunity heatmap (expectancy/win-rate version live; Sharpe & momentum overlays slated next).
- [x] Export APIs (CSV/JSON) for both backtest logs and generated signals.
- [x] Multi-timeframe comparison view with indicator leaderboard and recommended combination per asset.
- ✅ Chat UI now renders guardrail status, backend disclaimers, and message-level warnings/errors (2025-10-19).
- ✅ AI Market Pulse, Financial Psychology Scorecard, and strategy preview endpoints exposed via conversation API (2025-10-20).

### Phase 5 – Deployment, Guardrails & Scaling (Planned)
**Goals**
- Harden the system for multi-user usage with resource controls and observability.

**Key Deliverables**
- [ ] Quota policies (per-user lookback limits, max concurrent jobs, symbol allowlist).
- [~] Risk disclaimer injection and mandatory acknowledgements on signal delivery. *(Frontend gating + banner shipped 2025-10-19; backend policy + audit logging pending.)*
- [ ] Containerized services (Docker/Compose) with CI pipelines.
- [ ] Monitoring stack (metrics for job latency, error rates, data freshness).

### Phase 6 – Core Financial AI Engine (Planned)
**Goals**
- Profile individual trader behavior, risk posture, and performance patterns.
- Blend personal history with cohort benchmarks and market telemetry for adaptive guidance.
- Expose explainable AI signals (scores, pulse indicators, portfolio nudges) to users and downstream services.

**Key Deliverables**
- [ ] User behavior profiler capturing entries/exits, stop-loss adherence, asset mix, and win ratio.
- [ ] Mistake analytics that flag repeated errors (overtrading, revenge trading, emotional entries).
- [ ] Self-learning feedback loop ingesting user approvals/rejections to tune future suggestions.
- [ ] Risk-to-reward evaluator per trade using rolling history + ML filter telemetry.
- [ ] Benchmarking pipeline comparing similar users (timeframe, asset class, risk appetite).
- [ ] "AI Market Pulse" composite index (0–100 fear↔greed) combining network, sentiment, and internal flow data.
- [ ] Portfolio posture models (Conservative/Balanced/Aggressive) recalibrated monthly with volatility inputs.
- [ ] Goal-aware strategy recommender (capital preservation, steady yield, aggressive growth).
- [ ] Glassnode (and allied) on-chain ingestion enriching behavioral analytics.
- [ ] Fusion layer marrying internal user behavior with external network metrics for predictive modeling.
- [ ] News/NLP ingestion generating real-time sentiment scores feeding pulse & recommendations.
- [ ] Multi-modal price predictor combining sentiment, technical, and behavioral features.

### Phase 7 – AI Companion & Coaching Layer (Planned)
**Goals**
- Deliver an adaptive conversational coach that matches each trader’s tone, cadence, and confidence.
- Proactively engage users with training, accountability check-ins, and emotional support loops.
- Maintain conversational memory to personalize guidance and mood handling over time.

**Key Deliverables**
- [ ] Chat interface supporting two-way conversations initiated by either user or AI.
- [ ] Conversation starters & follow-ups triggered by activity (“سلام، امروز بازار رو چطور می‌بینی؟”).
- [ ] Coach personas (Strict, Calm, Precise) with parameterized response styles.
- [ ] Personalized teach-back flows referencing latest mistakes and achievements.
- [ ] Daily touchpoints asking about trading activity and confidence.
- [ ] Mood-aware trading prompts that flag agitation, fatigue, or overconfidence.
- [ ] Self-review loop assessing signal outcomes and reporting accuracy back to users.
- [ ] Real-time “live coach” mode monitoring metrics and intervening mid-trade.
- [ ] Sentiment/mood classifier over chat text (anxiety, greed, exhaustion) to steer responses.
- [ ] Emotionally adaptive replies (“امروز عجله داری، شاید بهتره فقط مارکت رو ببینی.”) tied to detected state.
- [ ] Auto-generated weekly reports summarizing behavior, emotions, and performance.
- [ ] Persona tuning based on accepted/rejected advice and conversational tone.

### Phase 8 – Financial Psychology Intelligence (Planned)
**Goals**
- Detect cognitive biases and emotional triggers that degrade performance.
- Recommend corrective exercises and cooldowns to improve mental resilience.
- Quantify individual and collective psychological states for trading health.

**Key Deliverables**
- [ ] Bias detector covering FOMO, loss aversion, revenge trading, anchoring، و غیره.
- [ ] Mental conditioning playbook with targeted exercises per diagnosed bias.
- [ ] "Financial Psychology Score" index with trend tracking per user.
- [ ] Stress-pattern recognizer spanning chat tone + trade cadence.
- [ ] Educational content hub mapping pro-trader mindsets to actionable habits.
- [ ] Pre-trade emotional guard clause (“تو اخیراً بعد از ضرر سریع ترید می‌کنی”).
- [ ] Emotional event logging for longitudinal analysis and cohort insights.
- [ ] Behavioral reminders (“معمولاً دوشنبه‌ها مضطربی، ترید نکن.”) driven by historical affect data.
- [ ] Speech/text analysis highlighting ناامیدی یا اعتماد به نفس کاذب.
- [ ] "Emotional Cooldown" automation pausing advice after severe losses.
- [ ] Group-level emotional analytics charting community-wide signals.
- [ ] EQ-focused curriculum to raise trader emotional intelligence.

### Phase 9 – Market Intelligence & Fusion Analytics (Planned)
**Goals**
- Build a multi-source market brain that merges internal datasets with external feeds.
- Predict short- and mid-term price action using behavioral + technical + sentiment layers.
- Operationalize the AI Market Pulse and whale intelligence in trading workflows.

**Key Deliverables**
- [ ] Automated TA sweep over user-specific instruments, exporting insights to the orchestrator.
- [ ] Data fusion connectors (Glassnode, CoinGecko, Binance, sentiment archives).
- [ ] Pattern mining service surfacing historical analogues to current market state.
- [ ] Short-term move predictor driven by sentiment velocity + volume anomalies.
- [ ] Whale behavior tracker comparing user flow vs. large wallet activity.
- [ ] Price models leveraging the AI Market Pulse as a core feature.
- [ ] News ingestion with historical reaction matching (headline impact library).
- [ ] Forecast ensemble blending technical, behavioral، and news models with confidence scores.

## Cross-Cutting Backlog
- Automate nightly data ingestion & cleanup.
- Parameter sweep framework for strategy tuning, indicator combination search, and sensitivity analysis.
- Deployment of ML inference microservice with GPU fallback.
- Continuous validation suite (regression tests comparing metrics vs baselines).
- Strategy-compilation regression suite (ensures identical prompts continue to produce equivalent executable strategies).
- Credential management for exchange APIs if extending to live trading.
- Sentiment data lake linking internal chat logs, trade history، و جریان اخبار بیرونی.
- Privacy & consent framework governing behavioral AI features and retention policies.
- Human-in-the-loop reviewer console for AI suggestions، risk overrides، و coaching escalation.
- Model registry + experiment tracking for AI Market Pulse و پیش‌بینی‌های چندوجهی.

## Metrics & Checkpoints
- **Backtesting SLA:** responses < 2 min for 1-year daily backtests.
- **Signal latency:** < 10 seconds per prompt after intent resolution.
- **Model refresh cadence:** monthly retrains with automated benchmark comparison.
- **User satisfaction proxy:** at least 80% of prompts resolved without fallback/manual intervention.

## Immediate Next Steps
1. Document the BTCUSDT end-to-end flow (`orchestrator/README.md`, `docs/prompt_orchestration.md`) and incorporate cache management tips. ✅ (2025-10-09)
2. Implement strategy compiler + indicator explorer to translate prompt narratives into executable plans with ranked indicator mixes.
3. Add artifact rotation/overwrite safeguards for Java exporters to avoid `FileAlreadyExistsException` on repeat runs. ✅ (2025-10-09)
4. Acquire pre-2020 historical data and regenerate long-horizon backtests. ✅ (2025-10-09)
5. ✅ Wire the unified response envelope into the HTTP façade for external clients. *(2025-10-09)*
6. Deliver indicator leaderboard visualizations in the dashboard for quick comparison across timeframes.
7. Stand up sentiment/news ingestion pipeline feeding AI Market Pulse prototypes.
8. Draft AI Companion persona matrix and conversational memory schema.
9. Scope behavioral bias detection MVP (feature list, data sources, evaluation plan).
10. Extend new frontend compliance banners with backend audit logging + policy checks (Phase 5 follow-up).
11. Gradually migrate Vitest/Vite to patched releases to clear `esbuild` advisory flagged by `npm audit`.

---
_Updated: 2025-10-19_
