import json
import os
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from orchestrator.market_pulse import compute_market_pulse


def test_market_pulse_uses_news_feed_when_available():
    with tempfile.TemporaryDirectory() as tmpdir:
        feed_path = Path(tmpdir) / "news.json"
        now = datetime.now(tz=UTC)
        feed = [
            {
                "sentiment": 0.8,
                "impact": 1.0,
                "published_at": (now - timedelta(hours=1)).isoformat(),
            },
            {
                "sentiment": -0.2,
                "impact": 0.5,
                "published_at": (now - timedelta(hours=2)).isoformat(),
            },
        ]
        feed_path.write_text(json.dumps(feed), encoding="utf-8")

        cache_path = Path(tmpdir) / "cache.json"
        whale_path = Path(tmpdir) / "whale.txt"
        whale_path.write_text("0.66", encoding="utf-8")

        with patch.dict(os.environ, {
            "AI_MARKET_PULSE_ENABLED": "1",
            "AI_NEWS_FEED_PATH": str(feed_path),
            "AI_MARKET_PULSE_CACHE_PATH": str(cache_path),
            "AI_WHALE_HEAT_PATH": str(whale_path),
        }, clear=False), \
                patch("orchestrator.market_pulse.BehaviourStore.from_env", return_value=None):
            snapshot = compute_market_pulse(allow_cache=False)

    assert 0 <= snapshot.pulse <= 100
    assert snapshot.components["sentiment"] > 0.5  # derived from positive feed
    assert snapshot.components["whale"] == 0.66