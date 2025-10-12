"""Lazy AI Market Pulse snapshotter.

Produces a lightweight fear/greed style metric (0–100) using the data already
available inside the repository. External integrations (Glassnode, news feeds)
can be wired later—the hooks are structured to make those additions trivial.
"""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Optional

from .behaviour import BehaviourStore
from market_data.news_sentiment import compute_news_sentiment

_CACHE_MAX_AGE = timedelta(minutes=5)


def _env_float(name: str, default: float) -> float:
    value = os.getenv(name)
    if value is None:
        return default
    try:
        return float(value)
    except ValueError:
        return default


_DEFAULT_USER_FLOW_WEIGHT = _env_float("AI_MARKET_PULSE_USER_FLOW_WEIGHT", 0.35)
_DEFAULT_SENTIMENT_WEIGHT = _env_float("AI_MARKET_PULSE_SENTIMENT_WEIGHT", 0.35)
_DEFAULT_ONCHAIN_WEIGHT = _env_float("AI_MARKET_PULSE_ONCHAIN_WEIGHT", 0.15)
_DEFAULT_WHALE_WEIGHT = _env_float("AI_MARKET_PULSE_WHALE_WEIGHT", 0.15)


@dataclass(slots=True)
class MarketPulseSnapshot:
    timestamp: datetime
    pulse: int  # 0 (fear) .. 100 (greed)
    components: Dict[str, float]

    def as_dict(self) -> Dict[str, Any]:
        payload = asdict(self)
        payload["timestamp"] = self.timestamp.astimezone(UTC).isoformat()
        return payload


def _env_flag(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.lower() in {"1", "true", "yes", "on"}


def _load_float_env(path_env: str, default: float = 0.0) -> float:
    path = os.getenv(path_env)
    if not path:
        return default
    try:
        content = Path(path).read_text(encoding="utf-8").strip()
        if not content:
            return default
        return float(content)
    except Exception:
        return default


def _load_cache(path: Path) -> Optional[MarketPulseSnapshot]:
    if not path.exists():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        timestamp = datetime.fromisoformat(payload["timestamp"])
        if datetime.now(tz=UTC) - timestamp.astimezone(UTC) > _CACHE_MAX_AGE:
            return None
        return MarketPulseSnapshot(
            timestamp=timestamp,
            pulse=int(payload.get("pulse", 50)),
            components={
                key: float(value)
                for key, value in (payload.get("components") or {}).items()
            },
        )
    except Exception:
        return None


def _save_cache(path: Path, snapshot: MarketPulseSnapshot) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(snapshot.as_dict(), ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def _compute_user_flow_score(store: Optional[BehaviourStore]) -> float:
    if store is None:
        return 0.5
    totals = store.aggregate_totals()
    prompts = totals.get("prompts_total", 0)
    executions = totals.get("executions_total", 0)
    if prompts <= 0:
        return 0.5
    ratio = executions / max(prompts, 1)
    return max(0.0, min(1.0, ratio))


def _compute_sentiment_score() -> float:
    feed_path_env = os.getenv("AI_NEWS_FEED_PATH")
    sentiment_value: Optional[float] = None
    if feed_path_env:
        feed_path = Path(feed_path_env).expanduser()
        try:
            max_age = int(os.getenv("AI_NEWS_FEED_MAX_AGE_HOURS", "12") or 12)
        except ValueError:
            max_age = 12
        try:
            half_life = float(os.getenv("AI_NEWS_FEED_HALF_LIFE_HOURS", "6") or 6)
        except ValueError:
            half_life = 6.0
        sentiment_value = compute_news_sentiment(
            feed_path,
            max_age_hours=max(1, max_age),
            decay_half_life_hours=max(0.5, half_life),
        )

    if sentiment_value is None:
        sentiment_raw = _load_float_env("AI_NEWS_SENTIMENT_PATH", 0.0)
        sentiment_value = sentiment_raw

    sentiment_clamped = max(-1.0, min(1.0, sentiment_value))
    return 0.5 + 0.5 * sentiment_clamped


def _compute_onchain_score() -> float:
    return max(0.0, min(1.0, _load_float_env("AI_ONCHAIN_HEAT_PATH", 0.5)))


def _compute_whale_score() -> float:
    return max(0.0, min(1.0, _load_float_env("AI_WHALE_HEAT_PATH", 0.5)))


def _blend_components(values: Dict[str, float], weights: Dict[str, float]) -> float:
    weighted_total = 0.0
    weight_sum = 0.0
    for name, value in values.items():
        weight = weights.get(name, 0.0)
        if weight <= 0.0:
            continue
        weighted_total += value * weight
        weight_sum += weight

    if weight_sum <= 0.0:
        return 0.5
    return weighted_total / weight_sum


def compute_market_pulse(*, allow_cache: bool = True) -> MarketPulseSnapshot:
    cache_path_env = os.getenv("AI_MARKET_PULSE_CACHE_PATH")
    cache_path = Path(cache_path_env).expanduser() if cache_path_env else None

    if allow_cache and cache_path is not None:
        cached = _load_cache(cache_path)
        if cached is not None:
            return cached

    behaviour_store = BehaviourStore.from_env()
    user_flow = _compute_user_flow_score(behaviour_store)
    sentiment = _compute_sentiment_score()
    onchain = _compute_onchain_score()
    whale = _compute_whale_score()

    weights = {
        "user_flow": _DEFAULT_USER_FLOW_WEIGHT,
        "sentiment": _DEFAULT_SENTIMENT_WEIGHT,
        "onchain": _DEFAULT_ONCHAIN_WEIGHT,
        "whale": _DEFAULT_WHALE_WEIGHT,
    }
    total_weight = sum(weights.values())
    if total_weight <= 0:
        weights = {key: 1.0 for key in weights}
        total_weight = 4.0
    if total_weight != 1.0:
        weights = {key: value / total_weight for key, value in weights.items()}

    components = {
        "user_flow": round(user_flow, 4),
        "sentiment": round(sentiment, 4),
        "onchain": round(onchain, 4),
        "whale": round(whale, 4),
    }

    composite = _blend_components(components, weights)
    pulse_value = int(round(composite * 100))
    timestamp = datetime.now(tz=UTC)

    snapshot = MarketPulseSnapshot(
        timestamp=timestamp,
        pulse=pulse_value,
        components=components,
    )

    if cache_path is not None:
        _save_cache(cache_path, snapshot)

    return snapshot


def attach_market_pulse(envelope: Dict[str, Any]) -> None:
    if not _env_flag("AI_MARKET_PULSE_ENABLED", default=False):
        return

    snapshot = compute_market_pulse()
    artifacts = envelope.setdefault("artifacts", {})
    metrics = artifacts.setdefault("metrics", [])
    metrics.append({
        "label": "AI Market Pulse",
        "value": snapshot.pulse,
        "timestamp": snapshot.timestamp.astimezone(UTC).isoformat(),
        "components": snapshot.components,
    })
    envelope.setdefault("metadata", {}).setdefault("market_pulse", snapshot.as_dict())
