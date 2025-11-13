"""Lightweight news sentiment aggregator feeding the AI Market Pulse."""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from math import exp
from pathlib import Path
from typing import Iterable, Optional


@dataclass(slots=True)
class NewsSample:
    sentiment: float
    impact: float
    published_at: datetime

    @classmethod
    def from_json(cls, payload: dict[str, object]) -> Optional["NewsSample"]:
        try:
            sentiment = float(payload.get("sentiment"))
        except (TypeError, ValueError):
            return None
        if sentiment < -1.0 or sentiment > 1.0:
            sentiment = max(-1.0, min(1.0, sentiment))

        impact_raw = payload.get("impact")
        try:
            impact = float(impact_raw) if impact_raw is not None else 1.0
        except (TypeError, ValueError):
            impact = 1.0
        impact = max(0.0, impact)

        published_at_raw = payload.get("published_at") or payload.get("timestamp")
        if not isinstance(published_at_raw, str):
            return None
        try:
            published_at = datetime.fromisoformat(published_at_raw)
        except ValueError:
            return None
        if published_at.tzinfo is None:
            published_at = published_at.replace(tzinfo=UTC)
        else:
            published_at = published_at.astimezone(UTC)

        return cls(sentiment=sentiment, impact=impact, published_at=published_at)


def _iter_samples(feed_path: Path) -> Iterable[NewsSample]:
    if not feed_path.exists():
        return []

    try:
        content = feed_path.read_text(encoding="utf-8").strip()
    except OSError:
        return []

    if not content:
        return []

    samples: list[NewsSample] = []

    try:
        data = json.loads(content)
        if isinstance(data, list):
            for entry in data:
                if isinstance(entry, dict):
                    sample = NewsSample.from_json(entry)
                    if sample:
                        samples.append(sample)
        elif isinstance(data, dict):
            sample = NewsSample.from_json(data)
            if sample:
                samples.append(sample)
    except json.JSONDecodeError:
        # Try newline-delimited JSON as fallback
        for line in content.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(entry, dict):
                sample = NewsSample.from_json(entry)
                if sample:
                    samples.append(sample)

    return samples


def compute_news_sentiment(
    feed_path: Path,
    *,
    max_age_hours: int = 12,
    decay_half_life_hours: float = 6.0,
) -> Optional[float]:
    """Aggregate the sentiment of recent news items into a scalar -1..1.

    Weighting rules:
    - Articles older than ``max_age_hours`` are ignored.
    - Each article is weighted by ``impact`` multiplied by an exponential decay
      derived from ``decay_half_life_hours`` (defaults to 6h).
    - If no articles qualify, ``None`` is returned so callers can fallback to
      alternative sources.
    """

    now = datetime.now(tz=UTC)
    window_start = now - timedelta(hours=max(1, max_age_hours))
    half_life = max(0.5, decay_half_life_hours)

    samples = [sample for sample in _iter_samples(feed_path) if sample.published_at >= window_start]
    if not samples:
        return None

    weighted_total = 0.0
    weight_sum = 0.0
    decay_constant = 0.6931471805599453 / (half_life * 3600.0)  # ln(2) / half_life_seconds

    for sample in samples:
        age_seconds = max(0.0, (now - sample.published_at).total_seconds())
        decay_weight = 1.0 if half_life == 0 else exp(-decay_constant * age_seconds)
        weight = sample.impact * decay_weight
        if weight <= 0.0:
            continue
        weighted_total += sample.sentiment * weight
        weight_sum += weight

    if weight_sum <= 0.0:
        return None

    value = weighted_total / weight_sum
    return max(-1.0, min(1.0, value))