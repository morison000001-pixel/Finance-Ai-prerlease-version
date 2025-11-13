# Market Data Services

The `market_data/` directory contains the ingestion scaffolding that feeds market and
news signals into Finance-AI. Only the public-safe entry points are provided here; the
production connectors, rate-limit logic, and proprietary normalization rules remain in
our private infrastructure.

## Components

- `pulse_ingest.py` – Schedules lightweight snapshot imports for candles, depth, and
  volatility metrics. The default configuration reads from synthetic feeds so
  developers can exercise the orchestration path without hitting paid APIs.
- `news_sentiment.py` – Demonstrates the text-processing contract used by the
  orchestration layer. Hook it up to the internal NLP stack once you have access to the
  secure language models.
- `feature_store/` – Storage extensions that translate raw feeds into features
  compatible with the analytics and ML layers. Production feature definitions ship in
  a separate private repository.
- `telemetry/` – Health and heartbeat monitors used during development to ensure data
  freshness without exposing operational runbooks.

## Working With Market Data

1. Request API credentials and ingestion quotas from `dataops@finance-ai.team` before
   hitting any external endpoints.
2. Use environment variables (see `orchestrator/requirements.txt`) to point the
   ingestion scripts at your sandbox environments.
3. Keep sample outputs synthetic and anonymised when collaborating in the public repo.

Questions and access requests can be directed to the Data Operations squad via the
private Slack channel `#market-data`.
