# Finance-AI Stack

End-to-end research playground for **Persian + English trading copilots**. The project stitches together:

- 🧠 *Prompt Orchestrator* — A Python bridge that parses natural language requests (for example، «با استراتژی RSI یه بک تست بگیر») and routes them to executable plans.
- 📈 *TA4J Backtests* — A customized fork of the TA4J Java engine that emits rich trade logs, chart CSVs, and ML-friendly telemetry.
- 🤖 *ML Filter Pipeline* — Python tooling to train and evaluate XGBoost classifiers that throttle trades before they hit the ledger.
- 📦 *Artifact Exporters* — Market data caches, chart builders, and audit logs ready to plug into a UI or delivery workflow.

This README replaces the upstream TA4J documentation and focuses on the integrated, multi-language stack that lives in this repository.

---

## 📚 Table of contents

1. [Architecture](#-architecture)
2. [Prerequisites](#-prerequisites)
3. [Quickstart](#-quickstart)
4. [Backtesting with TA4J](#-backtesting-with-ta4j)
5. [Prompt Orchestrator CLI](#-prompt-orchestrator-cli)
6. [Machine-Learning Pipeline](#-machine-learning-pipeline)
7. [Repository Map](#-repository-map)
8. [Data & Artifact Hygiene](#-data--artifact-hygiene)
9. [Development Tasks](#-development-tasks)

---

## 🏗 Architecture

| Layer | Tech | Purpose |
| --- | --- | --- |
| Natural-language orchestration | Python 3.12 (rule-based core under `orchestrator/`) | Parses prompts, builds execution plans, and runs or simulates jobs. |
| Backtesting engine | Java 21 + Maven (`ta4j-core`, `ta4j-examples`) | Strategy library extended with Solana & BTC scalper templates, ML hooks, richer exporters. |
| ML trade filter | Python + XGBoost (`ml/`) | Trains gradient-boosted models on trade CSVs, exposes telemetry/visualization tooling. |
| Data plumbing | Local caches (`market-data/`, `solana-datasets/`) | Binance klines, chart CSVs, backtest logs. Ignored by git to keep the repo lean. |
| Copilot UI | `trading-copilot-ui/` | React/Vite trading copilot (English + Farsi prototypes, provider-agnostic). |

Communication is file + CLI based today (JSON envelopes, CSV artifacts). An API surface can sit on top once the orchestrator graduates from prototype status.

> Planning a public release? See [docs/public-release-plan.md](docs/public-release-plan.md) for the authoritative checklist, review [docs/THIRD_PARTY_NOTICES.md](docs/THIRD_PARTY_NOTICES.md), run `python scripts/prepare_public_release.py --output dist/public`, and verify every shipped dependency license via `npx license-checker --summary`.

---

## 🧰 Prerequisites

- **Java 21** (Temurin, Oracle, or any OpenJDK 21 build). Install system-wide or unpack under `OpenJDK21/` (ignored by git).
- **Maven 3.9+**. A cached distribution lives under `apache-maven-3.9.6/` for air-gapped setups—feel free to remove or replace.
- **Python 3.12** with `pip`. A convenience venv (`gdrive_venv/`) already exists but you can create your own for reproducibility.
- **Node 18+** *(optional)* if you plan to experiment with the `ui/` folder.
- Git LFS is *not* required—the heavy binaries were stripped from history.

---

## 🚀 Quickstart

```bash
# 1. Clone or update your fork, then drop into the repo
git clone https://github.com/morison000001-pixel/finance-AI-.git
cd finance-AI-

# 2. Create a fresh Python environment (optional but recommended)
python3.12 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r orchestrator/requirements.txt -r ml/requirements.txt

# 3. Verify the Java toolchain
mvn -v

# 4. Run a smoke-test backtest (synthetic data, no downloads)
mvn -pl ta4j-examples exec:java -Dexec.args="--synthetic --range=3d"

# 5. Ask the orchestrator to interpret a Persian prompt
python -m orchestrator.cli "با استراتژی rsi برای من یک بک تست روی BTCUSDT در تایم فریم 1h و بازه 90d انجام بده" --pretty --dry-run
```

All generated CSVs land in `solana-datasets/` and market data caches under `market-data/`. These directories are git-ignored so you can iterate without polluting history.

---

## 📊 Backtesting with TA4J

The Java side stays close to upstream TA4J while adding:

- Solana/BTC scalper templates that emit ML telemetry.
- CSV & JSON exporters tuned for downstream visualizers.
- CLI flags for ML gating (`--ml-model`, `--ml-threshold`).

### Build & test

```bash
# Compile everything (Java 21 toolchain required)
mvn clean install

# Run only the example runner with synthetic data
mvn -pl ta4j-examples exec:java \
  -Dexec.args="--synthetic --range=3d --ml-threshold=0.6"

# Inspect freshly generated datasets
ls -1 solana-datasets/
```

Need real Binance klines? Drop `--synthetic` and the runner downloads data on demand, reusing files under `market-data/<SYMBOL>/<TIMEFRAME>/`.

---

## 🗣 Prompt Orchestrator CLI

Located under `orchestrator/`, the CLI turns natural language into executable plans and optionally runs them immediately.

Common workflows:

```bash
# Pretty-print the interpreted plan (no execution)
python -m orchestrator.cli "BTCUSDT backtest با استراتژی macd" --pretty --dry-run

# End-to-end execution with cached Binance klines
python -m orchestrator.cli "بک تست 90 روزه سولانا روی تایم‌فریم 15m" --execute --pretty --save orchestrator/logs/sol_backtest.json

# Force synthetic datasets for fast QA
python -m orchestrator.cli "یک تست سریع برای rsi می‌خوام" --execute --synthetic

# Override an active psychology cooldown (use sparingly)
python -m orchestrator.cli "می‌خوام همین الان ترید کنم" --execute --override-cooldown
```

Want the classifier to lean on an LLM? Export a compliant endpoint via
`AI_INTENT_LLM_ENDPOINT` + `AI_INTENT_LLM_API_KEY` (optionally set
`AI_INTENT_LLM_MODEL`). The router validates JSON output, retries once when
confidence/symbol/timeframe are missing, and falls back to heuristics if the
model never meets the acceptance threshold. Tune thresholds with
`AI_INTENT_LLM_ACCEPT_CONFIDENCE` and `AI_INTENT_LLM_RETURN_FLOOR` if needed.

Artifacts:

- JSON responses (stdout or `--save` path) match `orchestrator/response_schema.py`.
- Audit logs append to `orchestrator/logs/audit.log.jsonl`.
- Execution drops charts/trades in `solana-datasets/` via the Java runner.

---

### Conversation API (lazy stub)

A lightweight FastAPI surface mirrors the CLI without forcing plan execution or
heavy data pulls until explicitly requested.

```bash
# Launch the API (install dependencies from orchestrator/requirements.txt)
uvicorn orchestrator.conversation.api:app --reload

# Example call
curl -X POST http://localhost:8000/v1/chat \
  -H "Content-Type: application/json" \
  -d '{"user_id": "demo-user", "message": "برای SOLUSDT بک تست بگیر", "dry_run": true}'

# Force through an active cooldown (not recommended for production callers)
curl -X POST http://localhost:8000/v1/chat \
  -H "Content-Type: application/json" \
  -d '{"user_id": "demo-user", "message": "همین الان بک تست بزن", "execute": true, "override_cooldown": true}'

# Fetch aggregate psychology summary (7-day window by default)
curl http://localhost:8000/v1/users/demo-user/psychology/summary
```

The response returns the orchestration envelope; set `execute=true` to trigger
real runs. Audit logs remain intact, and if `AI_EVENT_STREAM_URL` is present the
sanitized payload is published to the configured Redis stream.

### Guardrails & compliance (Phase 5)

Phase 5 adds runtime guardrails so multi-user deployments stay safe:

- `AI_ALLOWED_SYMBOLS` – comma-separated allowlist. Requests outside this list raise a 403.
- `AI_MAX_LOOKBACK_DAYS` – hard cap on historical range per job (default `365`).
- `AI_MAX_CONCURRENT_EXECUTIONS_PER_USER` – throttles simultaneous `execute=true` calls per user.
- `AI_SIGNAL_DISCLAIMER_TEXT` – customises the risk disclaimer sent with signal responses.

When a client wants to execute a signal plan via `/v1/chat`, it must acknowledge
the disclaimer once by sending `"accept_signal_disclaimer": true` in the request
body. If omitted, the API responds with `412 Precondition Failed` and returns the
disclaimer text so the UI can prompt the user. The CLI auto-accepts the disclaimer
for local development.

Set `AI_BEHAVIOUR_STORE_PATH` to persist lightweight user metrics in a local
SQLite feature store (`data/feature_store/behaviour.sqlite`, for example). The
store tracks prompt counts, execution totals, and last-plan metadata for quick
behavioural summaries.

When the behaviour store is configured you can also retrieve recent psychology
snapshots (sentiment, score, bias flags, recommendations) for a user via:

```bash
curl http://localhost:8000/v1/users/demo-user/psychology?limit=5
```

Need quick aggregates? Query the summary endpoint:

```bash
curl http://localhost:8000/v1/users/demo-user/psychology/summary?lookback_days=7
```

Need high-level signal context without rendering the Dash app? The façade now exposes structured signal cards and indicator statistics:

```bash
curl http://localhost:8000/charts/<DATASET_ID>/signals | jq
```
The response includes the latest trade snapshot, rolling hit-rate confidence, and rationale flags so downstream clients can mirror the dashboard cards.

Prefer a single payload bundling dashboard metrics, indicator stats, and feature store rollups? Ask the conversation API for the new Phase 4 surface:

```bash
curl http://localhost:8000/v1/surfaces/dashboards/latest | jq
curl "http://localhost:8000/v1/surfaces/dashboards/<DATASET_ID>?symbol=SOLUSDT&timeframe=1h" | jq
```
The response merges façade analytics, indicator-combination insights, and portfolio heatmap slices so UI clients can render tiles without fanning out to multiple services.

For raw artifacts, request JSON exports of chart bars or trade logs (with optional row limits) to integrate into notebooks or downstream analytics:

```bash
curl "http://localhost:8000/charts/<DATASET_ID>/chart.json?limit=100" | jq
curl "http://localhost:8000/charts/<DATASET_ID>/trades.json?limit=200" | jq
```

Want insight-ready indicator bundles without running a full backtest? The
HTTP façade now serves them directly:

```bash
curl "http://localhost:8000/insights/indicator-combinations?symbol=SOLUSDT&timeframe=1m" | jq
```

You can override the underlying analytics artefacts through
`AI_FEATURE_ANALYSIS_PATH` / `AI_TRAINING_REPORT_PATH`, which feed the same
recommender powering plan metadata.

Enable the Market Pulse card by toggling:

- `AI_MARKET_PULSE_ENABLED=1`
- optional metrics inputs: `AI_NEWS_SENTIMENT_PATH` (file containing value -1..1),
  `AI_ONCHAIN_HEAT_PATH` (0..1), and a cache location via `AI_MARKET_PULSE_CACHE_PATH`.
- optional news feed enrichment: set `AI_NEWS_FEED_PATH` to a JSON/JSONL feed of
  articles including `sentiment` (-1..1), `impact` (>=0), and `published_at`
  timestamps; tune freshness with `AI_NEWS_FEED_MAX_AGE_HOURS` (default 12) and
  decay weighting via `AI_NEWS_FEED_HALF_LIFE_HOURS` (default 6).
- optional LLM intent router: configure `AI_INTENT_LLM_ENDPOINT`,
  `AI_INTENT_LLM_API_KEY`, and optionally `AI_INTENT_LLM_MODEL`; when absent the
  rule-based heuristics handle classification.

Once enabled you can retrieve the snapshot directly from the conversation API:

```bash
curl "http://localhost:8000/v1/market/pulse?allow_cache=true"
```

Looking for execution benchmarks and mistake hotspots? The behaviour insight
endpoint returns user metrics, cohort comparisons, and common bias flags:

```bash
curl "http://localhost:8000/v1/users/demo-user/behaviour/insights?lookback_days=30"
```

Every orchestrated prompt now enriches the response envelope with
`artifacts.behaviour` data (`profile`, `insights`) so client applications can
surface execution rates, failure deltas vs. cohort, and the top three bias
signals detected during the lookback window.

Phase 8 financial-psychology intelligence runs inline: the orchestrator labels
each message’s sentiment (Persian + English), blends behaviour-store metrics
with conversation memory to raise context-aware bias flags (loss aversion,
overtrading, emotional distress, stress patterns, impulse entries), computes a
0–100 psychology score with qualitative guidance, and emits behaviour-aware
recommendations, conditioning exercises, and cooldown automation. The rolling
summary lives under `artifacts.psychology.summary` while score cards, bias
flags, and conditioning plans surface in the main envelope. Configure
`AI_BEHAVIOUR_STORE_PATH` to persist snapshots in SQLite and build longitudinal
insights. Active psychology cooldowns still block executions unless the caller
sets the override flag.

Want to see the Phase 8 + Phase 9 stack without touching live data? Run the
mock demo which synthesises behaviour insights and market data in-memory:

```bash
python -m orchestrator.demo.mock_capabilities_demo
```

The script prints the assembled psychology artifacts alongside the market
intelligence snapshot so you can verify the orchestration flow end-to-end.

Phase 9 market-intelligence analytics extend the response envelope with a
technical sweep (SMA crossover bias, RSI, volatility, volume pressure), pattern
analogues, support/resistance estimates, whale-tracking stubs, short-term
forecast notes, and an ensemble posture score. Attachments live under
`artifacts.market_intelligence` with summary metadata at
`metadata.market_intelligence`. The module defaults to offline heuristics but
will load cached Binance klines when a dataset service is supplied or when
`AI_MARKET_INTEL_FETCH_ENABLED=1` is set and network access is permitted.

---

## 🧠 Machine-Learning Pipeline

The `ml/` folder trains and evaluates the XGBoost filter used by TA4J strategies.

```bash
# Train a booster on the latest backtest exports
python ml/train_xgboost.py \
  --input solana-datasets/solana_scalper_trades_*.csv \
  --output-model ml/models/solana_scalper_xgb.json \
  --output-report ml/models/solana_scalper_training_report.json

# Review feature importance & metrics
cat ml/models/solana_scalper_training_report.json | jq '.'

# Build an interactive Plotly chart from CSV exports
python ml/visualize_chart.py \
  --chart-csv solana-datasets/solana_scalper_chart_*.csv \
  --trades-csv solana-datasets/solana_scalper_trades_*.csv \
  --limit 20000 > chart.html
```

Need curated indicator bundles or explanations for orchestrated runs? The
`ml/insights.py` helpers expose the combination recommender, plan meta-evaluator,
and SHAP/logistic feature summaries now used by the orchestrator. Override the
artefact paths with `AI_FEATURE_ANALYSIS_PATH` / `AI_TRAINING_REPORT_PATH` to
experiment with alternate datasets.

The Java runner understands the saved booster via `--ml-model=PATH` or defaults to the classpath resource if you copy it under `ta4j-examples/src/main/resources/models/`.

---

## 🗂 Repository Map

```
.
├── ta4j-core/                 # Core Java indicators & strategy engine (MIT)
├── ta4j-examples/             # Example runners (Solana/BTC scalper, exporters)
├── orchestrator/              # Prompt interpreter, planner, execution bridge
├── ml/                        # XGBoost training scripts + visualization helpers
├── market-data/               # Binance cache (gitignored)
├── solana-datasets/           # Generated trade/chart CSVs (gitignored)
├── ui/                        # Experimental dashboard shell
├── OpenJDK21/, apache-maven/  # Optional local toolchains (gitignored)
└── ROADMAP.md                 # High-level delivery milestones
```

---

## 🧼 Data & Artifact Hygiene

To keep pushes painless, `.gitignore` already excludes heavy assets:

- `.venv/`, `gdrive_venv/` — Python environments
- `market-data/`, `solana-datasets/`, `ta4j-examples/solana-datasets/` — download caches & outputs
- `OpenJDK21*/`, `apache-maven*/` — optional local toolchains

If you add new generators (for example custom indicators exporting CSV/HTML), update `.gitignore` accordingly and avoid committing multi-hundred-MB binaries.

---

## 🛠 Development Tasks

- **Run Java tests:** `mvn -pl ta4j-core test`
- **Format Python code:** `ruff check orchestrator ml` *(install Ruff locally)*
- **Replay orchestrator audits:** `jq '.' orchestrator/logs/audit.log.jsonl`
- **Document plan contracts:** keep a `docs/` entry in sync when you extend the envelope schema.
- **Render chart overlays:** batch-generate PNG/SVG exports from existing datasets.
  ```powershell
  python -m analytics.chart_export --output-dir solana-datasets/overlays --formats png svg --overwrite
  ```
- **Launch a parameter sweep:** explore combinations without manual Maven loops.
  ```powershell
  python -m analytics.parameter_sweep --symbols SOLUSDT BTCUSDT --lookbacks 90d 180d --timeframes 1m 5m --ml-thresholds 0.55 0.65 --dry-run
  ```

Bug reports & feature requests live in the GitHub issue tracker. PRs are welcome—please include before/after artifacts (backtest CSVs, charts, JSON envelopes) when changing strategy logic so reviewers can verify signal quality.

---

Happy trading, and enjoy building bilingual research assistants! ⚡

