# Remaining Work Backlog

_Updated: 2025-11-13_

This backlog consolidates unresolved items across the Finance-AI stack. Tasks are grouped by domain and reference the originating files or discussions when possible.

## 1. Frontend – Finance AI Copilot

- ✅ **Backend override telemetry**: persist signal-disclaimer acknowledgements and guardrail overrides to the orchestrator audit log once the API exposes the hook (`components/ChatInterface.tsx`, `docs/ai_core_architecture.md`). _(2025-10-27)_
- ✅ **Cooldown UX coverage**: add Vitest scenarios for cooldown transitions, override approval failures, and error fallback flows (`components/__tests__/ChatInterface.test.tsx`). _(2025-10-28)_
- **Additional UI surfacing**:
  - ✅ Distinguish backend error types (network failure vs. cooldown denial) and route به بنرهای اختصاصی با پیام‌های پیش‌فرض و جزئیات اصلی (`ChatInterface.buildResponse`). _(2025-10-27)_
  - ✅ Render latency and warning badges in the transcript header when `msg.latencyMs` or `msg.warnings` exists. _(2025-10-27)_
  - ✅ Provide an entry point for acknowledging guardrail disclaimers خارج از ارسال پیام (دکمهٔ «نمایش تاییدیه» و مودال). _(2025-10-27)_
- ✅ **Performance**: split rarely used dashboards (Technical/Psychology) and large card bundles behind `React.lazy` to reduce the 470 kB main bundle (see `npm run build` output). _(2025-10-28)_
- ✅ **Routing**: add suspense/error boundaries for lazy dashboard routes and ensure fallback UI localised for Persian/English. _(2025-10-28)_
- ✅ **State persistence**: cache disclaimer acknowledgement and guardrail state per conversation so full-page refreshes do not forget prior acknowledgement (`ChatContext`, `guardrailApi.fetchStatus`). _(2025-10-28)_
- **Provider UX**: expose persona/tone selection in the Settings row and wire options through `ChatGenerationOptions`.
  - ✅ Persist persona و tone و حالت اجرا/هوش‌مصنوعی در localStorage برای تجربه پایدار. _(2025-10-27)_
- **Dependencies**: upgrade Vite/Vitest (≥3.2.4) once regression plan is ready to remediate the `esbuild` advisory flagged by `npm audit`.
- ✅ **Accessibility & i18n**: audit RTL handling for newly added compliance banners and guardrail cards; add tests to ensure assistive technology can read all labels (`aria-label`, role assignments). _(2025-10-28)_
- ✅ **Docs**: extend `trading-copilot-ui/README.md` with screenshots or GIFs and note the warning/error banner behaviour. _(2025-10-28)_
- ✅ **Compliance**: publish `docs/THIRD_PARTY_NOTICES.md` and reference it from the release checklist. _(2025-11-13)_

## 2. QA & Tooling

- **CI Enhancements**:
  - ✅ Added `npm audit --audit-level=high` gate to `.github/workflows/frontend-ci.yml` (2025-10-20).
  - ✅ Lint + coverage summaries now appended to `$GITHUB_STEP_SUMMARY` and coverage uploaded as an artifact (2025-10-20).
- **Coverage**: ✅ `npm run test:coverage` wired into CI with summary + artifact upload (2025-10-20).
- **ESLint**: ✅ Adopted ESLint + `@typescript-eslint` with `npm run lint:eslint` alongside `tsc --noEmit` (2025-10-20).
- **Bundle watchdog**: ✅ Added `npm run analyze` with rollup visualizer + CI artifact upload for bundle drift monitoring (2025-10-20).
- ✅ **Public release tooling**: document sanitized scope (`docs/public-release-plan.md`) and ship snapshot generator (`scripts/prepare_public_release.py`). _(2025-11-13)_
- **End-to-end smoke**: ✅ Playwright smoke test ensures mock provider round-trip and runs in CI with HTML report artifacts (2025-10-20).

## 3. Orchestrator & Conversation API

- **Phase 4/5 follow-ups** (see `ROADMAP.md`, `docs/ai_core_architecture.md`):
  - Implement strategy compiler & indicator explorer to translate narrative prompts into parameterised plans.
  - ✅ Stand up sentiment/news ingestion feeding the AI Market Pulse API responses (2025-10-20).
  - Finalise behavioural bias detection MVP (feature list, datasets, evaluation).
  - Wire frontend compliance banner to backend policy engine so acknowledgements unblock execution server-side, with audit log storage.
  - Deliver dashboard indicator leaderboard visualisations and HTTP façade endpoints that feed them.
- **Guardrail Policies**: complete quota enforcement (lookback caps, concurrent job limits, symbol allowlists) and surface policy rejections with detailed reason codes.
- ✅ **Monitoring**: add metrics (latency, error rate, data freshness) and dashboards per Phase 5 goals. _(2025-10-29)_
- **Containerisation**: author Docker/Compose definitions for orchestrator, façade, and auxiliary services; integrate with CI release pipeline. _(Orchestrator stack + worker now available via `docker-compose.orchestrator.yml`; façade packaging still pending.)_
- ✅ **Event Bus**: Redis Streams adapter shipped (`orchestrator/event_bus.py`, `event_stream.py`) with worker CLI and compose wiring (2025-10-27).
- ✅ **Memory Store**: PostgreSQL + pgvector backing store implemented (`orchestrator/memory_store.py`) and BehaviourStore bridge now syncs conversation history (2025-10-27).
- ✅ **Compliance APIs**: add REST endpoints to fetch disclaimer history and guardrail override audit trails for admin tooling. _(2025-10-28)_
- **API Error taxonomy**: standardise error codes for cooldown, guardrail, disclaimer, and quota violations so UI can branch cleanly.

## 4. Market Intelligence & Behaviour Analytics

- ✅ **AI Market Pulse**: ingest on-chain, whale, and news data sources; implement weighting, caching, freshness controls, and diagnostics (2025-10-20).
- **Behaviour profile**: complete feature store persistence; expose cohort comparisons and bias heatmaps via API (`/v1/users/{id}/behaviour/insights`).
- ✅ **Financial Psychology Score**: aggregate sentiment/bias telemetry into a scorecard endpoint powering cooldown UX (2025-10-20).
- **Strategy Meta-Evaluator**: ensure meta-model ranks candidate strategies before execution and returns rationale in response envelopes.
- **Explainability artifacts**: emit SHAP/feature importance charts per run and surface via façade endpoints.

## 5. Machine Learning Pipeline

- **Model refresh**: schedule monthly retraining of the XGBoost filter with automated benchmark comparison (accuracy, ROC AUC).
- **Ensemble experimentation**: prototype TCN/LightGBM models and document evaluation results.
- **Parameter sweeps**: automate indicator combination sweeps with persistence of top configurations by symbol/timeframe.
- **Data hygiene**: implement rotation/overwrite safeguards for exporters to prevent `FileAlreadyExistsException` when rerunning backtests.
- **Documentation**: publish an ADR covering model governance (MLflow/W&B adoption).

## 6. Java Backtesting Stack (ta4j-core / ta4j-examples)

- **TODO markers**: numerous upstream TODOs remain in the TA4J fork (e.g., strategy finalisation in `ta4j-examples/src/main/java/ta4jexamples/strategies/RSI2Strategy.java`, numerical method gaps in `ta4j-core/...`). Review and either resolve or document acceptance of upstream debt.
- **Unit tests**: migrate legacy JUnit4 TODOs (e.g., `BarTest`, `ChopIndicatorTest`) to comprehensive JUnit5 coverage with real assertions.
- **Numeric operations**: implement missing `Num` helper methods (`log10`, `pow`, `floor`) referenced by TODO comments.
- **Indicator validation**: ensure helper indicators check series compatibility and optimise algorithms flagged by TODOs (e.g., `LowestValueIndicator`, `VolumeIndicator`).
- **Strategy parity**: finalise RSI2 strategy parameters and document expected performance.

## 7. DevOps & Deployment

- **Security scanning**: integrate Snyk or GitHub Advanced Security for dependency and container scanning across Node, Python, and Java modules.
- **Secrets management**: define process (e.g., Azure Key Vault, AWS Secrets Manager) for production deployments; update deployment guide once chosen.
- **Environment bootstrapping**: provide IaC/automation for provisioning required infrastructure (databases, queues, storage buckets).
- **Release process**: create CHANGELOG automation and versioning strategy for frontend and backend artifacts.

## 8. Documentation

- **Screenshots**: add up-to-date UI captures for the chat, compliance banner, and dashboards.
- **API docs**: publish OpenAPI or Markdown reference for `/v1/chat`, guardrail endpoints, and new dashboard surfaces.
- **Testing playbook**: document Vitest, Maven, and Python test suites with pass/fail criteria.
- **Localization guide**: spell out how to add new languages to the chat interface and orchestrator responses.
- **Contributor guidelines**: extend `CONTRIBUTING.md` with coding standards (TypeScript, Python, Java) and the new QA checklist.

## 9. Immediate Follow-Up Actions

1. Upgrade Vite/Vitest stack or implement a mitigation plan for the `esbuild` advisory.
2. Instrument backend audit logging for disclaimer acknowledgements.
3. ✅ Add bundle analysis and `npm audit` steps to the frontend CI pipeline. _(Landed 2025-10-20)_
4. Expand Vitest coverage for guardrail/cooldown flows and publish coverage metrics.
5. ✅ Plan the event bus + memory store implementation to unlock Phase 6+ roadmap items. _(Redis Streams + Postgres/pgvector baseline landed 2025-10-27.)_

## 10. TA4J Integration

- ✅ **Indicator catalog sync**: orchestrator now proxies `ta4j-service` metadata (`GET /v1/indicators/explore`) and the generated registry overlay includes the Java indicator identifiers (`indicator_registry.generated.yaml`). _(2025-10-27)_
- ✅ **Signal execution bridge**: `/v1/signals/execute` validates requests, calls the Spring service, and publishes `signals.execution.requested` events via Redis Streams for downstream workers. _(2025-10-27)_
- ✅ **Dataset acquisition**: `/v1/datasets/request` publishes `datasets.requested` events (Binance/AlphaVantage inputs) so workers can trigger the Java loaders without manual CLI steps. _(2025-10-27)_
- ✅ **Backtest automation**: `/v1/backtests/request` publishes `backtests.requested` events for Solana scalper/reversal and long-horizon runs so Java workers can execute and feed artifacts into the dashboards. _(2025-10-27)_
- ✅ **ML trade filters**: expose `XGBoostJsonPredictor`, `MlTradeFilter`, and related telemetry from `ta4jexamples/solana/ml` to guardrail/plan evaluation so AI decisions can lean on Java ML approvals. _(2025-10-27)_
- ✅ **Performance reporting**: consume `PerformanceReportGenerator`, `TradingStatementGenerator`, and TA4J analysis criteria to enrich AI-produced strategy summaries with PnL/drawdown metrics and report artifacts. _(2025-10-28)_

## 11. Public Release Checklist

- ✅ Draft public release plan covering scope, exclusions, and approval flow (`docs/public-release-plan.md`). _(2025-11-13)_
- ✅ Automate sanitized snapshot creation (`scripts/prepare_public_release.py`). _(2025-11-13)_
- **Pending**: Final maintainer sign-off on what stays private (orchestrator, ML, proprietary datasets) ahead of v1 public tag.
- **Pending**: Populate release notes template with dependency audit results and known limitations.
- **Pending**: Run the release script to `dist/public`, review the tree, and attach the artifact to the v1 launch PR.

---

This document should be regenerated whenever major features land to keep the backlog accurate. Contributions are welcome—open issues/PRs should link back to the relevant checklist item above.
