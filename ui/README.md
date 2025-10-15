# Solana Scalper Dashboard

Interactive dashboard for visualizing Solana scalper backtests. The app reads
CSV exports produced by `ta4jexamples.solana.SolanaScalperBacktest` and renders
candlesticks, volume, equity curve, and trade annotations in the browser.

## Quick start

1. Make sure the backtest has emitted chart and trade CSVs under
   `solana-datasets/`. If not, run the Java backtest first:

   ```bash
   mvn -pl ta4j-examples exec:java \
     -Dexec.args="--range=30d --ml-threshold=0.55"
   ```

2. Install the UI dependencies (preferably in a virtual environment):

   ```bash
   python -m pip install -r ui/requirements.txt
   ```

3. Launch the dashboard:

   ```bash
   python ui/solana_dashboard.py
   ```

The app opens at `http://127.0.0.1:8050/` by default. Use the dropdown to select
any exported chart. The view now includes:

- Candlestick chart with entry (green) and exit (red) markers
- Equity curve overlay sharing the time axis
- Volume histogram with a synchronized hover cursor
- Semi-transparent trade duration highlights (green for winners, red for losses)
- Responsive stat cards summarizing bars processed, signal counts, win rate,
  average hold, and average return
- Signal insight cards showing the latest trade context, confidence window, and rationale flags
- Local indicator leaderboard ranking guardrails by win rate within the selected dataset
- Feature store leaderboard aggregating top strategy runs across symbols/timeframes (requires `AI_FEATURE_STORE_PATH`)
- Multi-timeframe comparison cards/tables recommending the strongest timeframe per symbol (feature store powered)
- Portfolio opportunity heatmap highlighting the best expectancy buckets across the feature store

Use the **Download PNG/SVG** buttons to capture a static snapshot of the current
chart (requires `kaleido`, bundled in `requirements.txt`). All statistics are
recomputed when you switch datasets, so you can quickly compare performance
across backtest windows.

## Notes

- The dashboard automatically searches for files named
  `solana_scalper_chart_*.csv`. It also looks for matching
  `solana_scalper_trades_*.csv` files to compute trade metrics.
- To deploy behind an application server, replace `app.run_server(debug=True)` in
  `solana_dashboard.py` with your preferred WSGI integration and set
  `debug=False`.
- Plotly provides built-in range sliders and zoom controls; use them to inspect
  periods of interest or zoom into individual trades.
- The companion FastAPI façade in `ui/http_facade.py` surfaces chart/trade
  metadata and file links. Launch it with `uvicorn ui.http_facade:app --reload`
  to provide JSON endpoints that orchestrator responses can embed directly.
- Portfolio heatmap and feature store leaderboards depend on DuckDB aggregates.
  Point the dashboard at your feature store by exporting `AI_FEATURE_STORE_PATH`
  before launching:

  ```bash
  export AI_FEATURE_STORE_PATH=$PWD/analytics/feature_store.duckdb
  python ui/solana_dashboard.py
  ```
