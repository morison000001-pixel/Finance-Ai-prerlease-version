# AI × ta4j Integration — Stage 1 Domain Blueprint

_Date: 2025-10-24_

## 1. Scope & Outcomes
- Provide a canonical inventory of ta4j indicators, strategies, and analytic utilities that must be callable by the AI orchestrator and surfaced in the UI.
- Define a contract (REST/gRPC friendly) that transports metadata and execution results between the Java stack (ta4j) and the Python/TypeScript layers.
- Establish documentation patterns so future ta4j additions automatically appear in the AI tooling catalogue.

## 2. Domain Mapping

### 2.1 Indicator Families (ta4j-core)
| Category | Representative Packages | Notes |
| --- | --- | --- |
| Trend / Moving Averages | `org.ta4j.core.indicators.trend.*` | SMA, EMA, WMA, DEMA, KAMA, Ichimoku components |
| Momentum / Oscillators | `org.ta4j.core.indicators.momentum.*` | RSI, Stochastic, CCI, ROC, Williams %R |
| Volatility | `org.ta4j.core.indicators.volatility.*` | Bollinger Bands, ATR, Keltner Channels |
| Volume | `org.ta4j.core.indicators.volume.*` | OBV, VWAP, Chaikin |
| Pattern / Custom | `org.ta4j.core.indicators.pattern.*`, `custom.*` | Candlestick, Heiken Ashi |
| Statistical | `org.ta4j.core.indicators.statistics.*` | Z-score, Standard Deviation, Variance |
| Price Transforms | `org.ta4j.core.indicators.helpers.*` | TypicalPrice, MedianPrice |

Action: auto-discover classes implementing `Indicator` via reflection, group by package prefix, capture constructor signatures for parameter metadata.

### 2.2 Strategy Building Blocks
- Base classes: `Strategy`, `Rule`, `BaseStrategy`, `BaseRule`.
- Rule families: `rules.*` (crossing, thresholds, boolean combos).
- Example compositions in `ta4j-examples/strategies/**` (e.g., MovingMomentumStrategy, GlobalExtremaStrategy).

Action: catalogue prebuilt strategies with inputs + configuration, expose builder template (entry rule, exit rule, risk controls) so AI can assemble or modify.

### 2.3 Analytical Services
- Backtesting: `analysis`, `analysis.criteria`, `reports` packages.
- Walk-forward & bots: `ta4j-examples/backtesting`, `walkforward`, `bots`.

Action: define which evaluations (sharpe, profit factor, max drawdown) must be returned to AI consumers.

## 3. API Contract Draft

### 3.1 Service Boundary
- Java microservice (Spring Boot or Micronaut) exposing REST/JSON; gRPC optional for low-latency orchestration.
- Authentication via service token (forward-compatible with user scoped tokens if needed).

### 3.2 Endpoints (REST examples)

| Method | Path | Purpose | Response |
| --- | --- | --- | --- |
| `GET` | `/metadata/version` | Service build info, ta4j commit, schema version | `{ serviceVersion, ta4jVersion, generatedAt }`
| `GET` | `/indicators` | Paginated list of indicators | `[IndicatorDescriptor]`
| `GET` | `/indicators/{id}` | Detailed metadata incl. constructor signature, defaults, example usage | `IndicatorDescriptor`
| `POST` | `/indicators/{id}/evaluate` | Compute indicator values over candle series | `IndicatorResult` (series, stats, warnings)
| `GET` | `/strategies` | List prebuilt ta4j strategies | `[StrategyDescriptor]`
| `POST` | `/strategies/compose` | Build ad-hoc strategy from rules payload | `StrategyDescriptor` (normalized) + validation messages
| `POST` | `/strategies/run` | Execute strategy on supplied candles | `BacktestResult` (trades, performance metrics, indicator traces)
| `POST` | `/analytics/evaluate` | Run analysis criteria (Sharpe, profit, drawdown, etc.) | `AnalysisSummary`

### 3.3 Schema Sketches

**IndicatorDescriptor**
```json
{
  "id": "macd",
  "displayName": "Moving Average Convergence Divergence",
  "category": "trend",
  "package": "org.ta4j.core.indicators.trend",
  "ta4jClass": "org.ta4j.core.indicators.MACDIndicator",
  "inputs": [
    { "type": "price_series", "field": "close" }
  ],
  "parameters": {
    "fastPeriod": { "type": "int", "default": 12, "min": 2, "max": 120 },
    "slowPeriod": { "type": "int", "default": 26, "min": 3, "max": 240 },
    "signalPeriod": { "type": "int", "default": 9, "min": 2, "max": 60 }
  },
  "supportsTimeframes": ["1m", "5m", "15m", "1h", "4h", "1d"],
  "tags": ["trend", "oscillator"],
  "examples": [
    {
      "strategyId": "macd_cross",
      "description": "Bullish when MACD crosses above signal",
      "entryRules": ["macd > signal"],
      "exitRules": ["macd < signal"],
      "notes": "Requires EMA indicators internally"
    }
  ]
}
```

**StrategyDescriptor**
```json
{
  "id": "moving_momentum",
  "displayName": "Moving Momentum Strategy",
  "indicatorDependencies": ["sma", "rsi"],
  "parameters": {
    "shortSma": { "type": "int", "default": 5, "min": 2, "max": 50 },
    "longSma": { "type": "int", "default": 20, "min": 5, "max": 200 },
    "rsiOversold": { "type": "float", "default": 30 },
    "rsiOverbought": { "type": "float", "default": 70 }
  },
  "entryRule": "crossedOver(shortSma, longSma) && rsi < rsiOversold",
  "exitRule": "crossedUnder(shortSma, longSma) || rsi > rsiOverbought",
  "riskControls": ["maxDrawdown", "takeProfit"]
}
```

**BacktestResult**
```json
{
  "strategyId": "prompt_generated_20251024_001",
  "timeframe": "1h",
  "symbol": "BTCUSDT",
  "from": "2024-01-01T00:00:00Z",
  "to": "2024-06-30T00:00:00Z",
  "trades": [
    { "entryTime": "2024-02-03T12:00:00Z", "entryPrice": 42000, "exitTime": "2024-02-05T10:00:00Z", "exitPrice": 43500, "profitPct": 3.57 }
  ],
  "performance": {
    "netProfitPct": 18.4,
    "maxDrawdownPct": -6.1,
    "sharpeRatio": 1.42,
    "profitFactor": 1.9
  },
  "indicatorSnapshots": {
    "macd": [ { "time": "2024-02-03T12:00:00Z", "value": 0.00056 } ]
  },
  "warnings": ["Insufficient data for warm-up period"]
}
```

### 3.4 Error Envelope
- Standard error object: `{ code, message, details?, retryable }`
- Domain codes: `INDICATOR_NOT_FOUND`, `PARAMETER_INVALID`, `BACKTEST_FAILED`, `DATA_GAP`.

## 4. Data Requirements
- Historical candles: OHLCV with resolution metadata; align with existing `market_data` ingestion formats.
- Indicator parameter bounds & defaults stored centrally (source-of-truth in Java, synced nightly to orchestrator YAML).
- Strategy audit trail: store prompt, normalized strategy payload, execution summary for compliance.

## 5. Documentation & Synchronization Workflow
1. Java service runs reflection utility at build time → emits `ta4j-catalog.json`.
2. CI artifact published; orchestrator downloads and regenerates `indicator_registry.yaml` via converter script.
3. Frontend consumes the registry via existing guardrail/plan builder contexts.
4. Version pinning: include `catalogVersion` in API responses; orchestrator caches and validates compatibility.

## 6. Next Steps (Stage 2 Inputs)
- Prototype the reflection-based catalog generator within `ta4j-core` (Java unit tests verifying output coverage).
- Define DTOs and controllers for the endpoints above; pick dependency injection framework.
- Draft orchestrator client interfaces and update plan builder to use the new metadata source.

---
Owner: AI Platform Guild  •  Reviewers: Trading Intelligence, Backend Java, Orchestrator AI
