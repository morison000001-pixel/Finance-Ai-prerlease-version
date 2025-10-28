# Prompt Orchestrator Prototype

This module provides a temporary rule-based bridge between natural language
prompts and the execution contracts defined in `docs/prompt_orchestration.md`.
It will eventually be replaced (or augmented) by an LLM-backed interpreter, but
having a deterministic baseline helps with end-to-end testing while the AI
layer is trained.

## Usage

Activate the existing virtualenv (`gdrive_venv`) or any Python 3.12+ environment
with the ML requirements installed (plus `pip install -r orchestrator/requirements.txt`
for the indicator registry parser, strategy compiler, and indicator explorer),
then run:

```bash
# Dry-run: interpret + plan without launching the backtest
python -m orchestrator.cli "با استراتژی rsi برای من یک بک تست روی BTCUSDT در تایم فریم 1h و بازه 90d انجام بده" --pretty

# Full execution against live Binance klines (caches under market-data/)
python -m orchestrator.cli "با استراتژی rsi برای من یک بک تست روی BTCUSDT در تایم فریم 1h و بازه 90d انجام بده" --execute --pretty --save orchestrator/logs/btcusdt_backtest.json

# Fast smoke-test using the 3-day synthetic generator
python -m orchestrator.cli "با استراتژی rsi برای من یک بک تست روی BTCUSDT بگیر" --execute --synthetic --pretty
```

The `--save` flag persists the full envelope (metadata, plan, execution logs, and
artifacts) for regression diffing. When `--execute` is supplied without `--synthetic`,
the orchestrator downloads Binance klines on demand, storing them under
`market-data/<SYMBOL>/<TIMEFRAME>/` and reusing the cache on subsequent runs.
Java backtests drop chart & trade CSVs in `solana-datasets/` with symbol-aware
filenames (for example, `btcusdt_scalper_trades_20251009_095959.csv`).

Example response (abridged to highlight structure):

```json
{
  "metadata": {
    "request_id": "...",
    "prompt": "با استراتژی rsi برای من یک بک تست روی BTCUSDT در تایم فریم 1h و بازه 90d انجام بده",
    "user_id": "demo-user",
    "duration_ms": 10842,
    "flags": { "dry_run": false, "execute": true, "synthetic": false, "saved": true }
  },
  "intent": {
    "name": "Backtest",
    "confidence": 0.62,
    "entities": { "symbol": "BTCUSDT", "timeframe": "1h", "lookback": "90d", "strategy": "rsi" }
  },
  "plan": {
    "jobs": [
      {
        "runner": "java-ta4j",
        "payload": {
          "symbol": "BTCUSDT",
          "dataset": { "source": "binance", "timeframe": "1h", "lookback": "90d" },
          "strategy": { "name": "rsi" },
          "ml_filter": { "enabled": true, "model_path": "ml/models/solana_scalper_xgb.json", "threshold": 0.6 }
        }
      }
    ]
  },
  "execution": {
    "status": "SUCCEEDED",
    "jobs": [
      {
        "status": "SUCCEEDED",
        "artifacts": {
          "chart_files": ["btcusdt_scalper_chart_20251009_095959.csv"],
          "datasets": ["btcusdt_scalper_trades_20251009_095959.csv"],
          "logs": ["...maven stdout..."]
        }
      }
    ]
  }
}
```

Pass `--pretty` to format JSON for humans or `--save PLAN.json` to keep a copy
for integration tests. Use `--execute` to run the plan immediately, and `--dry-run`
to log the would-be commands without actually launching them. `--synthetic`
forces the backtest dataset to use the synthetic generator for fast local runs
so the orchestrator can be tested without large downloads. Synthetic runs are
clamped to the latest 3-day window to keep turnaround tight when charts stream
inline.

When `--execute` is supplied, the orchestrator invokes the Java backtest runner.
Chart HTML is streamed inline; CSV artifacts are persisted so other services can
reuse them. Re-running the same job reuses cached klines and appends to
`solana-datasets/` unless the filename already exists (Java exporters currently
log a warning instead of overwriting).

Each invocation also appends a sanitized JSONL audit record under
`orchestrator/logs/audit.log.jsonl`; chart HTML is truncated so the log remains
lightweight.

The orchestrator validates that the Solana XGBoost trade filter remains enabled
with a safe threshold and that the model artifact is present before executing
jobs. If the filter is disabled, thresholds dip below the recommended floor, or
the model file is missing, the request is rejected with a descriptive guardrail
error so compliance and risk policies stay enforced automatically.

## Event Bus & Memory Store

The orchestrator can publish plan/audit telemetry onto Redis Streams (or any
future adapter) and persist rich conversation memory in PostgreSQL + pgvector.

Key environment variables:

- `AI_EVENT_BUS_BACKEND=redis`
- `AI_EVENT_STREAM_URL=redis://redis:6379/0`
- `AI_EVENT_STREAM` (optional stream name override)
- `AI_MEMORY_STORE_URL=postgresql://finance:finance@memory-db:5432/finance_ai`
- `AI_MEMORY_STORE_SCHEMA=ai_memory`
- `AI_MEMORY_STORE_EMBED_DIM=1536`

Bring up the local stack (Redis + Postgres + API + worker) via:

```bash
make compose-up
```

The conversation API will be available on `http://localhost:8080`, while
`orchestrator.event_worker` tails guardrail/audit events and acknowledges them
through the same event bus.

### TA4J Service Bridge

- `GET /v1/indicators/explore` proxies the Spring Boot `ta4j-service` catalog so the UI can filter indicators and strategies with the same metadata the Java stack exposes.
- `POST /v1/signals/execute` validates the indicator against the merged registry, calls the ta4j-service `/signals/execute` endpoint, and emits a `signals.execution.requested` event onto Redis Streams. Workers can subscribe to that stream to launch the actual Java backtests and publish status updates.
- `POST /v1/datasets/request` accepts dataset acquisition intents (Binance bulk archives, AlphaVantage daily exports), validates the requested window, and publishes a `datasets.requested` event so workers can trigger the Java loaders.
- `POST /v1/backtests/request` queues Solana scalper/reversal and long-horizon backtests (`backtests.requested` events) so downstream workers can run the Java pipelines and stream artifacts back to the dashboards.

Run `make compose-up` to start Redis, the ta4j-service container, the conversation
API, and the event worker together; the orchestrator will emit signal execution
events even if downstream consumers are offline (the Redis stream retains them
until acknowledged).
The intent router currently supports:

- `Backtest` (English or Persian mentions of "backtest" / "بک تست")
- `Signal` (سیگنال, signal)
- `Scan` (best opportunity, اسکن)
- `HoldAdvice` (hold, هولد)

Everything else falls back to `Unknown` and emits a clarification request. The
plan builder consults the indicator registry, a lightweight strategy compiler,
and an heuristic indicator explorer so multi-indicator prompts (e.g.,
"استراتژی ترکیبی RSI و MACD") map to concrete payloads with default
parameters plus ranked recommendations for adjacent indicators. It always
ensures a chart post-processor is present so the UI layer can embed the Plotly
visualization and trade dataset without storing large static images.
