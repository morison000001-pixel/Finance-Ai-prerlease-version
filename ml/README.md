# Solana Scalper ML Pipeline

This directory hosts the machine learning workflow that augments the TA4J scalper
strategy with a gradient-boosted trade filter.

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
  --input ..\solana-datasets\solana_scalper_trades_*.csv \
  --output-model models\solana_scalper_xgb.json \
  --output-report models\solana_scalper_training_report.json
```

Key outputs:

- `models/solana_scalper_xgb.json`: serialized XGBoost booster ready for
  embedding in the Java strategy.
- A JSON report capturing evaluation metrics, class distribution, and top
  feature importances.

### Optional flags

- `--test-size`: Adjust the validation split ratio (default `0.25`).
- `--scale-pos-weight`: Override the positive class weight. If omitted, the script
  infers the ratio from observed class counts.
- `--seed`: Random seed (default 1337).
- `--dry-run`: Validate inputs without training (useful for quick sanity checks).

## Next steps

After training, add the serialized model to the TA4J project (for example under
`ta4j-examples/src/main/resources/models/`). Save the booster as JSON (the
training script defaults to `*.json`) so the Java runtime can parse it. The
backtest accepts two new flags:

- `--ml-model=PATH` to point at the saved booster file (JSON or binary).
- `--ml-threshold=0.55` to tweak the required approval probability (0–1).

When the model is provided, the scalper will append an ML approval rule on top
of the existing indicator conditions before entering a long position.

## Running the Java backtest

Use the exec plugin so all runtime dependencies (including SLF4J/logback) are on
the classpath:

```bash
mvn -pl ta4j-examples exec:java \
  -Dexec.args="--synthetic --range=3d --ml-model=solana-datasets/solana_scalper_xgb.json --ml-threshold=0.6"
```

Omit the `--ml-model` flag to run the baseline rules-only strategy, or swap the
path/threshold to experiment with different boosters.
