# ta4j-examples (Project-Specific Notes)

This directory extends the upstream ta4j examples with additional tooling for the Finance-AI project. The new utilities help us acquire deep historical datasets and replay long-horizon backtests without manual file management.

## Monthly archive downloader

`ta4jexamples.solana.BinanceMonthlyArchiveDownloader` pulls Binance bulk archives (https://data.binance.vision) for a given symbol/timeframe, unpacks them into `solana-datasets/binance_archives/<SYMBOL>/<INTERVAL>/<year>/<month>`, and builds a merged CSV suitable for multi-year analysis.

Usage:

```bash
./apache-maven-3.9.6/apache-maven-3.9.6/bin/mvn -pl ta4j-examples exec:java -Dexec.mainClass=ta4jexamples.solana.BinanceMonthlyArchiveDownloader -Dexec.args="--symbol=SOLUSDT --interval=1m --from=2018-01 --to=2020-12"
```

Key flags:

- `--symbol=<PAIR>` – defaults to `SOLUSDT`.
- `--interval=<binance_interval>` – any interval supported by the Binance API (defaults to `1m`).
- `--from`, `--to` – `YYYY-MM` boundaries (inclusive).
- `--output=<path>` – overrides the root output directory.
- `--no-merge` – skip merged CSV creation.
- `--force` – re-download and overwrite existing CSVs.

After each run the merged CSV will live at `solana-datasets/binance_archives/<SYMBOL>/<INTERVAL>/<SYMBOL>-<INTERVAL>-<from>_to_<to>.csv` and is automatically detected by the scalper and reversal backtests when `--dataset` is omitted.

## Long-horizon backtest sweeps

`ta4jexamples.solana.LongHorizonBacktestRunner` automates consecutive backtest runs over a merged dataset. It slides a configurable window across the archive and reuses `SolanaScalperBacktest` for each slice.

```bash
./apache-maven-3.9.6/apache-maven-3.9.6/bin/mvn -pl ta4j-examples exec:java -Dexec.mainClass=ta4jexamples.solana.LongHorizonBacktestRunner -Dexec.args="--symbol=SOLUSDT --dataset=/abs/path/to/solana-datasets/binance_archives/SOLUSDT/1m/SOLUSDT-1m-2018-01_to_2025-09.csv --window-months=24 --step-months=12"
```

Flags:

- `--dataset=<file>` – merged CSV produced by the downloader (required).
- `--from`, `--to` – sliding window boundaries (`YYYY-MM`).
- `--window-months=<n>` – how many months per window (default 24).
- `--step-months=<n>` – how far to advance between windows (default 12).

Each window reuses the merged CSV and writes chart/trade artifacts with a run label that encodes the date span (`YYYY-MM_YYYY-MM`).

## Test notes

Headless servers skip chart-rendering tests automatically via `Assume` guards, so CI remains green without a display. Developers can still exercise chart tests locally by providing a GUI environment.
