"""Market intelligence and fusion analytics (Phase 9).

Provides enriched technical, behavioural, and external-feed insights that
augment the orchestrator response envelope. The implementation keeps external
connectors optional so the module remains fully offline-capable for tests and
local development.
"""
from __future__ import annotations

import csv
import json
import math
import os
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from statistics import pstdev
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from market_data.news_sentiment import compute_news_sentiment

from .market_data import BinanceDataError, BinanceDataService, DatasetInfo
from .plan_builder import Plan


@dataclass(slots=True)
class _Bar:
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float
    trades: float


def _env_flag(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.lower() in {"1", "true", "yes", "on"}


def _extract_primary_instrument(plan: Plan) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    for job in getattr(plan, "jobs", []) or []:
        if not isinstance(job, dict):
            continue
        payload = job.get("payload")
        if not isinstance(payload, dict):
            continue
        symbol = payload.get("symbol")
        timeframe = payload.get("timeframe")
        dataset = payload.get("dataset") if isinstance(payload.get("dataset"), dict) else {}
        lookback = dataset.get("lookback") if isinstance(dataset, dict) else None
        if symbol or timeframe:
            return symbol, timeframe, lookback
    return None, None, None


def _load_bars(dataset: DatasetInfo, *, limit: int = 500) -> List[_Bar]:
    rows: List[_Bar] = []
    try:
        with dataset.path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            for row in reader:
                try:
                    timestamp = datetime.fromisoformat(row["timestamp_iso"]).astimezone(UTC)
                    bar = _Bar(
                        timestamp=timestamp,
                        open=float(row["open"]),
                        high=float(row["high"]),
                        low=float(row["low"]),
                        close=float(row["close"]),
                        volume=float(row["volume"]),
                        trades=float(row.get("trades", 0.0) or 0.0),
                    )
                    rows.append(bar)
                except (KeyError, ValueError):
                    continue
    except OSError:
        return []
    if len(rows) > limit:
        return rows[-limit:]
    return rows


def _moving_average(series: Sequence[float], window: int) -> Optional[float]:
    if len(series) < window or window <= 0:
        return None
    return sum(series[-window:]) / float(window)


def _rsi(series: Sequence[float], period: int = 14) -> Optional[float]:
    if len(series) <= period:
        return None
    gains: List[float] = []
    losses: List[float] = []
    for current, previous in zip(series[-period:], series[-period - 1 : -1]):
        delta = current - previous
        if delta >= 0:
            gains.append(delta)
        else:
            losses.append(abs(delta))
    if not gains and not losses:
        return 50.0
    average_gain = sum(gains) / period if gains else 0.0
    average_loss = sum(losses) / period if losses else 0.0
    if math.isclose(average_loss, 0.0):
        return 100.0
    rs = average_gain / average_loss
    rsi = 100.0 - (100.0 / (1.0 + rs))
    return max(0.0, min(100.0, rsi))


def _volatility(returns: Sequence[float]) -> Optional[float]:
    if len(returns) < 5:
        return None
    return pstdev(returns)


def _returns(series: Sequence[float]) -> List[float]:
    result: List[float] = []
    for current, previous in zip(series[1:], series[:-1]):
        if math.isclose(previous, 0.0):
            continue
        result.append((current / previous) - 1.0)
    return result


def _volume_ratio(volumes: Sequence[float], *, window: int = 20) -> Optional[float]:
    if not volumes:
        return None
    baseline = _moving_average(volumes, window)
    if baseline in (None, 0.0):
        return None
    return volumes[-1] / baseline


def _clamp(value: float, minimum: float = 0.0, maximum: float = 1.0) -> float:
    return max(minimum, min(maximum, value))


def _compute_ta_sweep(bars: Sequence[_Bar]) -> Dict[str, Any]:
    if len(bars) < 10:
        return {
            "trend_bias": "NEUTRAL",
            "indicators": {},
            "notes": ["Insufficient market data for TA sweep."],
        }

    closes = [bar.close for bar in bars]
    volumes = [bar.volume for bar in bars]

    sma_short = _moving_average(closes, 20)
    sma_long = _moving_average(closes, 50)
    rsi = _rsi(closes, 14)
    returns = _returns(closes)
    volatility = _volatility(returns[-20:]) if returns else None
    volume_ratio = _volume_ratio(volumes)

    trend_bias = "NEUTRAL"
    if sma_short and sma_long:
        if sma_short > sma_long * 1.005:
            trend_bias = "BULLISH"
        elif sma_short < sma_long * 0.995:
            trend_bias = "BEARISH"

    momentum_signal = "NEUTRAL"
    if rsi is not None:
        if rsi >= 70:
            momentum_signal = "OVERBOUGHT"
        elif rsi <= 30:
            momentum_signal = "OVERSOLD"
        elif 55 <= rsi < 70:
            momentum_signal = "POSITIVE"
        elif 30 < rsi <= 45:
            momentum_signal = "NEGATIVE"

    volatility_pct = volatility * 100.0 if volatility is not None else None
    volume_pressure = None
    if volume_ratio is not None:
        if volume_ratio >= 1.3:
            volume_pressure = "BUY-SIDE"
        elif volume_ratio <= 0.7:
            volume_pressure = "SELL-SIDE"
        else:
            volume_pressure = "BALANCED"

    indicators = {
        "sma20": round(sma_short, 6) if sma_short is not None else None,
        "sma50": round(sma_long, 6) if sma_long is not None else None,
        "rsi14": round(rsi, 2) if rsi is not None else None,
        "volatility_pct": round(volatility_pct, 3) if volatility_pct is not None else None,
        "volume_ratio": round(volume_ratio, 3) if volume_ratio is not None else None,
    }

    notes: List[str] = []
    if trend_bias != "NEUTRAL":
        notes.append(f"Trend bias appears {trend_bias.lower()} (SMA20 vs SMA50).")
    if momentum_signal in {"OVERBOUGHT", "OVERSOLD"}:
        notes.append(f"RSI indicates {momentum_signal.lower()} conditions.")
    if volatility_pct is not None and volatility_pct >= 2.5:
        notes.append(f"Volatility elevated ({volatility_pct:.2f}% std dev of returns).")
    if volume_ratio is not None and abs(volume_ratio - 1.0) >= 0.3:
        notes.append(f"Volume spike detected ({volume_ratio:.2f}x baseline).")

    return {
        "trend_bias": trend_bias,
        "momentum": momentum_signal,
        "volume_pressure": volume_pressure,
        "indicators": indicators,
        "notes": notes,
    }


def _recent_pattern(bars: Sequence[_Bar]) -> str:
    if len(bars) < 15:
        return "INDETERMINATE"
    recent_high = max(bar.high for bar in bars[-15:-1])
    recent_low = min(bar.low for bar in bars[-15:-1])
    last = bars[-1]
    previous = bars[-2]
    if last.close > recent_high * 1.003:
        return "BREAKOUT"
    if last.close < recent_low * 0.997:
        return "BREAKDOWN"
    if abs(last.close - previous.close) / last.close <= 0.0015 and (recent_high - recent_low) / last.close <= 0.01:
        return "COMPRESSION"
    if last.close > previous.close and last.volume > previous.volume * 1.2:
        return "ACCUMULATION"
    if last.close < previous.close and last.volume > previous.volume * 1.2:
        return "DISTRIBUTION"
    return "RANGE"


def _find_analogues(bars: Sequence[_Bar], *, window: int = 12, tolerance: float = 0.015) -> List[Dict[str, Any]]:
    if len(bars) <= window + 5:
        return []
    closes = [bar.close for bar in bars]
    target_return = (closes[-1] / closes[-window]) - 1.0
    analogues: List[Dict[str, Any]] = []
    for idx in range(window, len(closes) - 4):
        reference_return = (closes[idx] / closes[idx - window]) - 1.0
        if abs(reference_return - target_return) > tolerance:
            continue
        subsequent = (closes[idx + 4] / closes[idx]) - 1.0
        analogues.append(
            {
                "window_start": bars[idx - window].timestamp.astimezone(UTC).isoformat(),
                "window_end": bars[idx].timestamp.astimezone(UTC).isoformat(),
                "match_return": round(reference_return, 4),
                "forward_return": round(subsequent, 4),
            }
        )
    return analogues[:5]


def _support_resistance(bars: Sequence[_Bar]) -> Dict[str, Any]:
    if len(bars) < 25:
        return {}
    recent = bars[-60:] if len(bars) >= 60 else bars
    highs = sorted({round(bar.high, 4) for bar in recent}, reverse=True)
    lows = sorted({round(bar.low, 4) for bar in recent})
    last_close = bars[-1].close
    resistance = next((level for level in highs if level > last_close), None)
    support = next((level for level in lows if level < last_close), None)
    return {
        "support": support,
        "resistance": resistance,
        "proximity_pct": round(abs(last_close - support) / last_close * 100.0, 2) if support else None,
    }


def _pattern_insights(bars: Sequence[_Bar]) -> Dict[str, Any]:
    pattern = _recent_pattern(bars)
    analogues = _find_analogues(bars)
    levels = _support_resistance(bars)
    return {
        "recent_pattern": pattern,
        "historical_analogues": analogues,
        "levels": levels,
    }


def _sentiment_velocity(insights: Optional[Dict[str, Any]]) -> Optional[float]:
    if not insights:
        return None
    metrics = insights.get("metrics") if isinstance(insights.get("metrics"), dict) else {}
    sentiment_change = insights.get("sentiment_change")
    if sentiment_change is None:
        sentiment_change = insights.get("sentiment_delta")
    try:
        velocity = float(sentiment_change)
    except (TypeError, ValueError):
        velocity = None
    if velocity is None:
        sentiment_direction = insights.get("sentiment_direction")
        if sentiment_direction == "UP":
            velocity = 0.1
        elif sentiment_direction == "DOWN":
            velocity = -0.1
    if velocity is None:
        return None
    execution_rate = metrics.get("execution_rate")
    if isinstance(execution_rate, (float, int)):
        velocity *= 1.0 + (execution_rate - 0.5)
    return velocity


def _load_json_env(path_env: str) -> Optional[Dict[str, Any]]:
    env_value = os.getenv(path_env)
    if not env_value:
        return None
    try:
        path = Path(env_value).expanduser()
        if not path.exists():
            return None
        content = path.read_text(encoding="utf-8").strip()
        if not content:
            return None
        return json.loads(content)
    except (OSError, json.JSONDecodeError):
        return None


def _whale_activity(insights: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    whale_heat = None
    whale_payload = _load_json_env("AI_WHALE_ACTIVITY_PATH")
    if isinstance(whale_payload, dict):
        whale_heat = whale_payload.get("flow_index") or whale_payload.get("whale_heat")
        try:
            whale_heat = float(whale_heat)
        except (TypeError, ValueError):
            whale_heat = None
    if whale_heat is None:
        heat_raw = os.getenv("AI_WHALE_HEAT_PATH")
        if heat_raw is not None:
            try:
                whale_heat = float(Path(heat_raw).read_text(encoding="utf-8").strip())
            except (OSError, ValueError):
                try:
                    whale_heat = float(heat_raw)
                except ValueError:
                    whale_heat = None
    heat_clamped = _clamp(float(whale_heat)) if isinstance(whale_heat, (int, float)) else None

    bias = "NEUTRAL"
    if heat_clamped is not None:
        if heat_clamped >= 0.65:
            bias = "ACCUMULATION"
        elif heat_clamped <= 0.35:
            bias = "DISTRIBUTION"

    execution_gap = None
    if insights:
        metrics = insights.get("metrics") if isinstance(insights.get("metrics"), dict) else {}
        execution_rate = metrics.get("execution_rate")
        if isinstance(execution_rate, (int, float)) and heat_clamped is not None:
            execution_gap = round((heat_clamped - execution_rate), 3)

    return {
        "whale_index": round(heat_clamped, 3) if heat_clamped is not None else None,
        "bias": bias,
        "execution_gap": execution_gap,
    }


def _news_reaction() -> Dict[str, Any]:
    feed_env = os.getenv("AI_NEWS_FEED_PATH")
    if not feed_env:
        return {"sentiment": None, "samples": 0}
    feed_path = Path(feed_env).expanduser()
    try:
        sentiment = compute_news_sentiment(feed_path)
    except Exception:  # noqa: BLE001
        sentiment = None
    sentiment_clamped = None if sentiment is None else max(-1.0, min(1.0, sentiment))
    reaction_label = "NEUTRAL"
    if sentiment_clamped is not None:
        if sentiment_clamped >= 0.25:
            reaction_label = "POSITIVE"
        elif sentiment_clamped <= -0.25:
            reaction_label = "NEGATIVE"
    return {
        "sentiment": sentiment_clamped,
        "reaction": reaction_label,
    }


def _short_term_forecast(
    *,
    ta_sweep: Dict[str, Any],
    sentiment_velocity: Optional[float],
    pulse_payload: Optional[Dict[str, Any]],
    whale_payload: Dict[str, Any],
) -> Dict[str, Any]:
    score_components: List[float] = []
    notes: List[str] = []

    trend_bias = ta_sweep.get("trend_bias")
    if trend_bias == "BULLISH":
        score_components.append(0.25)
        notes.append("Trend bias supports upside moves.")
    elif trend_bias == "BEARISH":
        score_components.append(-0.25)
        notes.append("Trend bias points to downside risk.")

    momentum = ta_sweep.get("momentum")
    if momentum == "POSITIVE":
        score_components.append(0.15)
    elif momentum == "NEGATIVE":
        score_components.append(-0.15)
    elif momentum == "OVERBOUGHT":
        score_components.append(-0.2)
        notes.append("Momentum stretched to the upside (overbought).")
    elif momentum == "OVERSOLD":
        score_components.append(0.2)
        notes.append("Momentum stretched to the downside (oversold).")

    volume_ratio = ta_sweep.get("indicators", {}).get("volume_ratio")
    if isinstance(volume_ratio, (int, float)):
        if volume_ratio >= 1.3:
            score_components.append(0.12)
            notes.append("Volume expansion with buyers in control.")
        elif volume_ratio <= 0.7:
            score_components.append(-0.12)
            notes.append("Volume drain signalling weak demand.")

    if sentiment_velocity is not None:
        velocity_clamped = max(-0.3, min(0.3, sentiment_velocity))
        score_components.append(velocity_clamped)
        if velocity_clamped > 0:
            notes.append("Trader sentiment improving (positive velocity).")
        elif velocity_clamped < 0:
            notes.append("Trader sentiment deteriorating (negative velocity).")

    pulse_score = None
    if pulse_payload and isinstance(pulse_payload.get("pulse"), (int, float)):
        pulse_score = float(pulse_payload["pulse"]) / 100.0
        score_components.append((pulse_score - 0.5) * 0.6)
        notes.append(f"AI Market Pulse at {pulse_payload['pulse']} feeds forecast.")

    whale_index = whale_payload.get("whale_index")
    if isinstance(whale_index, (int, float)):
        score_components.append((whale_index - 0.5) * 0.4)
        if whale_payload.get("bias") == "ACCUMULATION":
            notes.append("Whales accumulating relative to retail flow.")
        elif whale_payload.get("bias") == "DISTRIBUTION":
            notes.append("Whales distributing relative to retail flow.")

    raw_score = sum(score_components)
    score = max(-1.0, min(1.0, raw_score))
    direction = "SIDEWAYS"
    if score >= 0.2:
        direction = "UP"
    elif score <= -0.2:
        direction = "DOWN"

    confidence = _clamp(abs(score) * 1.1)

    return {
        "direction": direction,
        "score": round(score, 3),
        "confidence": round(confidence, 3),
        "notes": notes,
    }


def _forecast_ensemble(
    *,
    forecast: Dict[str, Any],
    pulse_payload: Optional[Dict[str, Any]],
    ta_sweep: Dict[str, Any],
    whale_payload: Dict[str, Any],
) -> Dict[str, Any]:
    score = forecast.get("score") or 0.0
    pulse = float(pulse_payload.get("pulse", 50.0)) / 100.0 if pulse_payload else 0.5
    whale = whale_payload.get("whale_index")
    whale_component = whale if isinstance(whale, (int, float)) else 0.5

    ensemble_score = (score * 0.4) + ((pulse - 0.5) * 0.35) + ((whale_component - 0.5) * 0.25)
    ensemble = max(-1.0, min(1.0, ensemble_score))

    ta_notes = ta_sweep.get("notes", [])
    top_signals = ta_notes[:2] if isinstance(ta_notes, list) else []

    posture = "BALANCED"
    if ensemble >= 0.3:
        posture = "RISK-ON"
    elif ensemble <= -0.3:
        posture = "RISK-OFF"

    return {
        "ensemble_score": round(ensemble, 3),
        "posture": posture,
        "drivers": top_signals,
    }


def generate_market_intelligence(
    *,
    plan: Plan,
    envelope: Dict[str, Any],
    behaviour_insights: Optional[Dict[str, Any]],
    dataset_service: Optional[BinanceDataService] = None,
) -> Dict[str, Any]:
    symbol, timeframe, lookback = _extract_primary_instrument(plan)
    dataset: Optional[DatasetInfo] = None
    bars: List[_Bar] = []

    fetch_allowed = dataset_service is not None or _env_flag("AI_MARKET_INTEL_FETCH_ENABLED", default=False)

    if symbol and timeframe and lookback and fetch_allowed:
        service = dataset_service or BinanceDataService()
        try:
            dataset = service.ensure_dataset(symbol=symbol, interval=timeframe, lookback=str(lookback))
            bars = _load_bars(dataset)
        except (BinanceDataError, OSError, ValueError):
            dataset = None
            bars = []
    ta_sweep = _compute_ta_sweep(bars)
    patterns = _pattern_insights(bars)
    whale_payload = _whale_activity(behaviour_insights)
    sentiment_velocity = _sentiment_velocity(behaviour_insights)
    pulse_payload = (envelope.get("metadata") or {}).get("market_pulse")
    short_term = _short_term_forecast(
        ta_sweep=ta_sweep,
        sentiment_velocity=sentiment_velocity,
        pulse_payload=pulse_payload,
        whale_payload=whale_payload,
    )
    ensemble = _forecast_ensemble(
        forecast=short_term,
        pulse_payload=pulse_payload,
        ta_sweep=ta_sweep,
        whale_payload=whale_payload,
    )
    news_payload = _news_reaction()

    return {
        "instrument": {
            "symbol": symbol,
            "timeframe": timeframe,
            "lookback": lookback,
            "dataset_source": dataset.source if dataset else None,
            "bars_sampled": len(bars),
        },
        "ta_sweep": ta_sweep,
        "pattern_insights": patterns,
        "whale_tracking": whale_payload,
        "short_term_forecast": short_term,
        "news_reaction": news_payload,
        "forecast_ensemble": ensemble,
    }


def attach_market_intelligence(
    *,
    envelope: Dict[str, Any],
    plan: Plan,
    behaviour_insights: Optional[Dict[str, Any]],
    dataset_service: Optional[BinanceDataService] = None,
) -> None:
    payload = generate_market_intelligence(
        plan=plan,
        envelope=envelope,
        behaviour_insights=behaviour_insights,
        dataset_service=dataset_service,
    )

    artifacts = envelope.setdefault("artifacts", {}).setdefault("market_intelligence", {})
    artifacts.update(payload)

    metadata = envelope.setdefault("metadata", {}).setdefault("market_intelligence", {})
    metadata["forecast"] = payload["forecast_ensemble"]
    metadata["trend_bias"] = payload["ta_sweep"].get("trend_bias")
    metadata["forecast_direction"] = payload["short_term_forecast"].get("direction")


__all__ = [
    "attach_market_intelligence",
    "generate_market_intelligence",
]
