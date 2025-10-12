"""Utilities for ingesting external data powering the AI Market Pulse.

This module intentionally keeps a pure-Python surface so it can run inside
scheduled jobs, GitHub Actions, or ad-hoc developer environments without extra
system dependencies. The ingest job hydrates three artefacts consumed by the
runtime:

- ``news_feed.json``      → referenced by ``AI_NEWS_FEED_PATH`` for sentiment.
- ``onchain_heat.txt``    → referenced by ``AI_ONCHAIN_HEAT_PATH`` for network heat.
- ``whale_heat.txt``      → referenced by ``AI_WHALE_HEAT_PATH`` for whale pressure.

Each artefact is optional—a missing source simply falls back to a neutral 0.5
score. The ingest functions are careful to clamp scores to ``0..1`` even when
upstream feeds use wider ranges (e.g., -1..1 or percentages).
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Iterable, Optional

__all__ = [
    "PulseIngestResult",
    "ingest_market_pulse",
    "main",
]


@dataclass(slots=True)
class PulseIngestResult:
    """Outcome of a market pulse ingest run."""

    output_dir: Path
    news_feed_path: Optional[Path]
    onchain_heat_path: Optional[Path]
    whale_heat_path: Optional[Path]
    stats: dict[str, Any]


def _load_json_source(source: str) -> Any:
    """Load JSON content from a filesystem path or HTTP(S) URL."""

    if source.startswith(("http://", "https://")):
        with urllib.request.urlopen(source, timeout=20) as response:  # noqa: S310 (controlled input)
            charset = response.headers.get_content_charset("utf-8")
            payload = response.read().decode(charset)
    else:
        payload = Path(source).expanduser().read_text(encoding="utf-8")

    if not payload.strip():
        return None

    try:
        return json.loads(payload)
    except json.JSONDecodeError:
        # fall back to newline-delimited JSON
        records = []
        for line in payload.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return records


def _normalise_news_entry(entry: dict[str, Any]) -> Optional[dict[str, Any]]:
    """Reduce heterogeneous news payloads into the canonical schema."""

    sentiment_keys = ("sentiment", "sentiment_score", "score", "value")
    sentiment: Optional[float] = None
    for key in sentiment_keys:
        value = entry.get(key)
        if value is None:
            continue
        try:
            sentiment = float(value)
            break
        except (TypeError, ValueError):
            continue
    if sentiment is None:
        return None
    if sentiment > 1 or sentiment < -1:
        # Some feeds provide 0..100 or -100..100 scores.
        if -100.0 <= sentiment <= 100.0:
            sentiment = sentiment / 100.0
        else:
            sentiment = math.tanh(sentiment)
    sentiment = max(-1.0, min(1.0, sentiment))

    impact_keys = ("impact", "weight", "relevance", "confidence")
    impact: float = 1.0
    for key in impact_keys:
        value = entry.get(key)
        if value is None:
            continue
        try:
            impact = float(value)
            break
        except (TypeError, ValueError):
            continue
    if impact < 0:
        impact = 0.0

    published_keys = ("published_at", "timestamp", "published", "date")
    published: Optional[str] = None
    for key in published_keys:
        value = entry.get(key)
        if isinstance(value, str) and value.strip():
            published = value.strip()
            break
    if published is None:
        return None
    try:
        published_at = datetime.fromisoformat(published)
    except ValueError:
        return None
    if published_at.tzinfo is None:
        published_at = published_at.replace(tzinfo=UTC)
    else:
        published_at = published_at.astimezone(UTC)

    headline = entry.get("headline") or entry.get("title")
    source = entry.get("source") or entry.get("provider")

    return {
        "sentiment": sentiment,
        "impact": max(0.0, impact),
        "published_at": published_at.isoformat(),
        "headline": headline,
        "source": source,
    }


def _iter_normalised_news(payload: Any) -> Iterable[dict[str, Any]]:
    if payload is None:
        return []

    if isinstance(payload, dict):
        if "articles" in payload and isinstance(payload["articles"], list):
            items = payload["articles"]
        elif "data" in payload and isinstance(payload["data"], list):
            items = payload["data"]
        else:
            items = [payload]
    elif isinstance(payload, list):
        items = payload
    else:
        return []

    normalised = []
    for item in items:
        if not isinstance(item, dict):
            continue
        entry = _normalise_news_entry(item)
        if entry:
            normalised.append(entry)
    return normalised


def _normalise_score(value: Any) -> Optional[float]:
    if value is None:
        return None
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return None

    if math.isnan(numeric) or math.isinf(numeric):
        return None

    if -1.0 <= numeric <= 1.0:
        return 0.5 + 0.5 * numeric
    if 0.0 <= numeric <= 1.0:
        return numeric
    if 0.0 <= numeric <= 100.0:
        return numeric / 100.0

    # fall back to logistic squashing to keep range bounded
    return 1.0 / (1.0 + math.exp(-numeric))


def _extract_onchain_heat(payload: Any) -> Optional[float]:
    if isinstance(payload, dict):
        candidates = []
        for key in (
            "heat",
            "score",
            "onchain_heat",
            "network_utilization",
            "utilization",
            "activity_index",
            "liquidity_score",
        ):
            candidates.append(_normalise_score(payload.get(key)))

        # Combine more specific factors if available.
        for key in ("whale_inflow", "dex_volume", "stablecoin_flow", "net_exchange_inflow"):
            candidates.append(_normalise_score(payload.get(key)))
        values = [value for value in candidates if value is not None]
        if values:
            return sum(values) / len(values)
    elif isinstance(payload, (int, float, str)):
        return _normalise_score(payload)
    return None


def _extract_whale_heat(payload: Any) -> Optional[float]:
    if isinstance(payload, dict):
        values = []
        for key in (
            "whale_pressure",
            "whale_score",
            "whale_inflow",
            "spot_whale_ratio",
            "derivatives_whale_ratio",
            "large_tx_count",
        ):
            values.append(_normalise_score(payload.get(key)))
        values = [value for value in values if value is not None]
        if values:
            return sum(values) / len(values)
    elif isinstance(payload, (int, float, str)):
        return _normalise_score(payload)
    return None


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _write_float(path: Path, value: float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"{value:.6f}\n", encoding="utf-8")


def ingest_market_pulse(
    *,
    output_dir: Path,
    news_source: Optional[str] = None,
    onchain_source: Optional[str] = None,
    whale_source: Optional[str] = None,
    max_news: int = 250,
) -> PulseIngestResult:
    """Hydrate artefacts consumed by ``compute_market_pulse``.

    Parameters mirror the env wiring so scheduled jobs can read the same config
    a developer would use locally.
    """

    output_dir = output_dir.expanduser()
    news_feed_path: Optional[Path] = None
    onchain_heat_path: Optional[Path] = None
    whale_heat_path: Optional[Path] = None

    stats: dict[str, Any] = {
        "news_items": 0,
        "news_source": news_source,
        "onchain_source": onchain_source,
        "whale_source": whale_source,
    }

    if news_source:
        payload = _load_json_source(news_source)
        items = list(_iter_normalised_news(payload))
        if max_news > 0:
            items = items[:max_news]
        if items:
            news_feed_path = output_dir / "news_feed.json"
            _write_json(news_feed_path, items)
            stats["news_items"] = len(items)
            stats["news_latest"] = items[0]["published_at"]

    if onchain_source:
        payload = _load_json_source(onchain_source)
        heat = _extract_onchain_heat(payload)
        if heat is not None:
            onchain_heat_path = output_dir / "onchain_heat.txt"
            _write_float(onchain_heat_path, max(0.0, min(1.0, heat)))
            stats["onchain_heat"] = round(heat, 4)

    if whale_source:
        payload = _load_json_source(whale_source)
        heat = _extract_whale_heat(payload)
        if heat is not None:
            whale_heat_path = output_dir / "whale_heat.txt"
            _write_float(whale_heat_path, max(0.0, min(1.0, heat)))
            stats["whale_heat"] = round(heat, 4)

    return PulseIngestResult(
        output_dir=output_dir,
        news_feed_path=news_feed_path,
        onchain_heat_path=onchain_heat_path,
        whale_heat_path=whale_heat_path,
        stats=stats,
    )


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Hydrate AI Market Pulse artefacts")
    parser.add_argument("--output", required=True, help="Directory where artefacts will be written")
    parser.add_argument("--news", help="Filesystem path or URL containing news sentiment payload")
    parser.add_argument("--onchain", help="Filesystem path or URL containing on-chain metrics")
    parser.add_argument("--whale", help="Filesystem path or URL containing whale flow metrics")
    parser.add_argument("--max-news", type=int, default=250, help="Maximum news records to keep per run")

    args = parser.parse_args(argv)
    result = ingest_market_pulse(
        output_dir=Path(args.output),
        news_source=args.news,
        onchain_source=args.onchain,
        whale_source=args.whale,
        max_news=args.max_news,
    )

    print(json.dumps(result.stats, ensure_ascii=False, indent=2))  # noqa: T201
    return 0


if __name__ == "__main__":  # pragma: no cover - CLI guard
    sys.exit(main())
