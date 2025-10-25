from __future__ import annotations

import json
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

from market_data.pulse_ingest import ingest_market_pulse
from orchestrator.market_pulse import compute_market_pulse


def _write_payload(path: Path, payload: object) -> Path:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def test_ingest_market_pulse_creates_expected_artifacts(monkeypatch) -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        base = Path(tmpdir)
        news_source = _write_payload(
            base / "news_raw.json",
            {
                "articles": [
                    {
                        "headline": "BTC rallies as whales accumulate",
                        "sentiment": 0.7,
                        "impact": 1.5,
                        "published_at": "2025-10-12T08:15:00+00:00",
                    },
                    {
                        "title": "Macro headwinds ease",
                        "score": 62,
                        "weight": 0.8,
                        "timestamp": "2025-10-12T06:30:00+00:00",
                    },
                ]
            },
        )

        onchain_source = _write_payload(
            base / "onchain_raw.json",
            {
                "network_utilization": 0.68,
                "dex_volume": 73.0,
                "net_exchange_inflow": -0.2,
            },
        )

        whale_source = _write_payload(
            base / "whale_raw.json",
            {
                "whale_pressure": 0.72,
                "large_tx_count": 58,
            },
        )

        result = ingest_market_pulse(
            output_dir=base,
            news_source=str(news_source),
            onchain_source=str(onchain_source),
            whale_source=str(whale_source),
            max_news=10,
        )

        assert result.news_feed_path is not None
        assert result.news_feed_path.exists()
        loaded_news = json.loads(result.news_feed_path.read_text(encoding="utf-8"))
        assert len(loaded_news) == 2
        assert loaded_news[0]["headline"] == "BTC rallies as whales accumulate"

        assert result.onchain_heat_path is not None
        onchain_value = float(result.onchain_heat_path.read_text(encoding="utf-8"))
        assert 0.0 <= onchain_value <= 1.0

        assert result.whale_heat_path is not None
        whale_value = float(result.whale_heat_path.read_text(encoding="utf-8"))
        assert 0.0 <= whale_value <= 1.0

        # Wire artefacts into compute_market_pulse end-to-end.
        monkeypatch.setenv("AI_NEWS_FEED_PATH", str(result.news_feed_path))
        monkeypatch.setenv("AI_ONCHAIN_HEAT_PATH", str(result.onchain_heat_path))
        monkeypatch.setenv("AI_WHALE_HEAT_PATH", str(result.whale_heat_path))
        snapshot = compute_market_pulse(allow_cache=False)

        assert snapshot.components["sentiment"] >= 0.5
        assert snapshot.components["onchain"] == round(onchain_value, 4)
        assert snapshot.components["whale"] == round(whale_value, 4)
    assert snapshot.weights["user_flow"] > 0
    assert snapshot.sources["sentiment"].endswith("news_feed.json")
    assert snapshot.freshness_seconds == 0


def test_market_pulse_cache_respects_custom_ttl(monkeypatch, tmp_path) -> None:
    cache_path = tmp_path / "pulse_cache.json"
    monkeypatch.setenv("AI_MARKET_PULSE_CACHE_PATH", str(cache_path))
    monkeypatch.setenv("AI_MARKET_PULSE_CACHE_TTL_MINUTES", "10")

    snapshot_initial = compute_market_pulse(allow_cache=True)
    snapshot_cached = compute_market_pulse(allow_cache=True)

    assert snapshot_cached.timestamp == snapshot_initial.timestamp
    assert snapshot_cached.freshness_seconds >= 0

    payload = json.loads(cache_path.read_text(encoding="utf-8"))
    payload["timestamp"] = (datetime.now(tz=UTC) - timedelta(minutes=11)).isoformat()
    cache_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    monkeypatch.setenv("AI_MARKET_PULSE_CACHE_TTL_MINUTES", "5")
    snapshot_new = compute_market_pulse(allow_cache=True)

    assert snapshot_new.timestamp > snapshot_initial.timestamp
    assert snapshot_new.freshness_seconds == 0
