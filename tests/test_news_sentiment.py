import json
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

from market_data.news_sentiment import compute_news_sentiment, NewsSample


def test_news_sample_from_json_parses_fields():
    now = datetime.now(tz=UTC)
    sample = NewsSample.from_json({
        "sentiment": 0.6,
        "impact": 0.8,
        "published_at": now.isoformat(),
    })

    assert sample is not None
    assert abs(sample.sentiment - 0.6) <= 1e-6
    assert abs(sample.impact - 0.8) <= 1e-6
    assert sample.published_at == now


def test_compute_news_sentiment_weights_recent_articles_higher():
    with tempfile.TemporaryDirectory() as tmpdir:
        path = Path(tmpdir) / "feed.jsonl"
        now = datetime.now(tz=UTC)
        entries = [
            {
                "sentiment": 0.9,
                "impact": 1.0,
                "published_at": (now - timedelta(hours=1)).isoformat(),
            },
            {
                "sentiment": -0.5,
                "impact": 1.0,
                "published_at": (now - timedelta(hours=10)).isoformat(),
            },
        ]
        path.write_text("\n".join(json.dumps(entry) for entry in entries), encoding="utf-8")

        score = compute_news_sentiment(path, max_age_hours=12, decay_half_life_hours=6)

        assert score is not None
        assert score > 0  # recent positive article dominates older negative one


def test_compute_news_sentiment_filters_stale_entries():
    with tempfile.TemporaryDirectory() as tmpdir:
        path = Path(tmpdir) / "feed.json"
        now = datetime.now(tz=UTC)
        entries = [
            {
                "sentiment": -0.9,
                "impact": 1.0,
                "published_at": (now - timedelta(hours=30)).isoformat(),
            }
        ]
        path.write_text(json.dumps(entries), encoding="utf-8")

        score = compute_news_sentiment(path, max_age_hours=12)

        assert score is None
