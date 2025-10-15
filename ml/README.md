# Solana Scalper ML Pipeline

This directory hosts the machine learning workflow that augments the TA4J scalper
strategy with gradient-boosted trade filters. The original XGBoost model now has a
sequence-aware LightGBM counterpart for cross-asset prompts.

## Prerequisites

1. Export a trade dataset from the Java backtest by running
   `ta4jexamples.solana.SolanaScalperBacktest`. The run will emit a CSV under
   `solana-datasets/` (relative to the project root).
2. Install the Python dependencies:

```bash
python -m pip install -r requirements.txt
```

## Training

Run the trainer and point it at one or more exported CSV files:

```bash
python train_xgboost.py \
  --input ../solana-datasets/solana_scalper_trades_*.csv \
  --output-model models/solana_scalper_xgb.json \
  --output-report models/solana_scalper_training_report.json
```

Key outputs:

- `models/solana_scalper_xgb.json`: serialized XGBoost booster ready for
  embedding in the Java strategy.
- A JSON report capturing evaluation metrics, class distribution, and top
  feature importances.
- Precision/recall diagnostics now rely on scikit-learn's
  `average_precision_score`, ensuring the reported PR-area is always
  well-defined (no negative segments) even on imbalanced validation splits.

### Optional flags

- `--test-size`: Adjust the validation split ratio (default `0.25`).
- `--scale-pos-weight`: Override the positive class weight. If omitted, the script
  infers the ratio from observed class counts.
- `--seed`: Random seed (default 1337).
- `--dry-run`: Validate inputs without training (useful for quick sanity checks).

## Next steps

After training, add the serialized model to the TA4J project (for example under
`ta4j-examples/src/main/resources/models/`). Save the booster as JSON (the
training script defaults to `*.json`) so the Java runtime can parse it. If no
`--ml-model` flag is provided, the scalper now falls back to a classpath model
(`models/solana_scalper_xgb.json`), keeping the ML filter enabled by default.
The backtest still accepts two flags for overrides:

- `--ml-model=PATH` to point at the saved booster file (JSON or binary).
- `--ml-threshold=0.55` to tweak the required approval probability (0–1).

When the model is provided, the scalper will append an ML approval rule on top
of the existing indicator conditions before entering a long position.

The backtest run also emits `solana_scalper_chart_*.csv` alongside the trade
dataset, containing one-minute OHLC bars with entry/exit signal counts and the
running equity curve—perfect for downstream chart rendering.

### Sequence-aware LightGBM model

Complement the XGBoost trade filter with a lagged-feature LightGBM classifier:

```bash
python train_sequence_model.py \
  --input ../solana-datasets/solana_scalper_trades_*.csv \
  --output-model models/solana_scalper_lgbm.txt \
  --output-report models/solana_scalper_lgbm_report.json
```

- `--lags` controls how many historical steps to include (default `1,2,3`).
- `--lag-columns` lets you customise the indicator fields that receive lagged
  copies. By default the script lags fast/slow EMAs, RSI, multi-timeframe trend
  flags, and volume/ATR signals.
- Set `--dry-run` to inspect the dataset after lag augmentation without fitting
  a model.

The resulting model file (`.txt`) can be loaded via LightGBM’s Python runtime or
converted to other formats (JSON/ONNX) for integration with downstream services.

### Interactive charts

Convert the exported CSVs into a zoomable HTML chart:

```bash
python visualize_chart.py \
  --chart-csv ../solana-datasets/solana_scalper_chart_20251008_000000.csv \
  --trades-csv ../solana-datasets/solana_scalper_trades_20251008_000000.csv \
  --limit 20000
```

By default the HTML markup is streamed to stdout—pipe it directly to your web
server response layer or to `less` for a quick peek. Pass `--output` only when
you explicitly need a file on disk. Adjust `--limit` (or omit it) depending on
how much history you want to load at once; very large files remain interactive
thanks to Plotly’s range slider and zoom controls.

## Running the Java backtest

Use the exec plugin so all runtime dependencies (including SLF4J/logback) are on
the classpath:

```bash
mvn -pl ta4j-examples exec:java \
  -Dexec.args="--synthetic --range=3d --ml-threshold=0.6"
```

Omit the `--ml-model` flag to rely on the bundled booster, or supply a custom
path/threshold to experiment with different models.

After the trade log, the backtest prints an **ML gate telemetry** section that
captures total evaluations, approvals, rejections, NaN pass-throughs, and
probability statistics. The same data is written to the Java logger, and you can
serialize it downstream via `MlTelemetrySnapshot.asMap()`.
