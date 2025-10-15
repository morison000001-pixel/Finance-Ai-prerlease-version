from pathlib import Path

import pytest
from fastapi.testclient import TestClient

try:
    import duckdb  # type: ignore  # noqa: F401
except Exception:  # pragma: no cover - skip guard
    duckdb = None  # type: ignore

from analytics.feature_store import ingest_trade_csv
from orchestrator.conversation.api import app

SAMPLE_CSV = """trade_id,entry_time_iso,exit_time_iso,gross_return_pct,net_return_pct,is_profitable
1,2025-01-01T00:00:00+00:00,2025-01-01T00:45:00+00:00,1.5,1.4,1
2,2025-01-01T00:45:00+00:00,2025-01-01T01:30:00+00:00,-0.7,-0.8,0
"""
SAMPLE_CSV_B = """trade_id,entry_time_iso,exit_time_iso,gross_return_pct,net_return_pct,is_profitable
1,2025-02-01T00:00:00+00:00,2025-02-01T00:30:00+00:00,2.1,2.0,1
2,2025-02-01T00:30:00+00:00,2025-02-01T01:00:00+00:00,1.9,1.7,1
"""


@pytest.fixture()
def client():
    return TestClient(app)


@pytest.mark.skipif(duckdb is None, reason="duckdb not importable")
def test_trade_metrics_endpoint_returns_ingested_records(tmp_path, client, monkeypatch):
    csv_path = tmp_path / "solana_scalper_trades_SOLUSDT_15m_demo.csv"
    csv_path.write_text(SAMPLE_CSV, encoding="utf-8")

    store_path = tmp_path / "feature_store.duckdb"
    ingest_trade_csv(csv_path, store_path)

    monkeypatch.setenv("AI_FEATURE_STORE_PATH", str(store_path))

    response = client.get("/v1/analytics/trade-metrics")
    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] == 1
    assert payload["items"][0]["dataset_id"].startswith("solana_scalper_trades")
    assert payload["items"][0]["symbol"] == "SOLUSDT"


def test_trade_metrics_endpoint_without_store(monkeypatch, client):
    monkeypatch.delenv("AI_FEATURE_STORE_PATH", raising=False)
    response = client.get("/v1/analytics/trade-metrics")
    assert response.status_code == 503


@pytest.mark.skipif(duckdb is None, reason="duckdb not importable")
def test_indicator_leaderboard_endpoint(tmp_path, client, monkeypatch):
    csv_low = tmp_path / "solana_scalper_SOLUSDT_1h_alpha.csv"
    csv_high = tmp_path / "solana_scalper_SOLUSDT_1h_beta.csv"

    csv_low.write_text(SAMPLE_CSV, encoding="utf-8")
    csv_high.write_text(SAMPLE_CSV_B, encoding="utf-8")

    store_path = tmp_path / "feature_store.duckdb"
    ingest_trade_csv(csv_low, store_path)
    ingest_trade_csv(csv_high, store_path)

    monkeypatch.setenv("AI_FEATURE_STORE_PATH", str(store_path))

    response = client.get(
        "/v1/analytics/indicator-leaderboard",
        params={"per_group": 1, "min_trades": 0},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["per_group"] == 1
    assert payload["count"] == 1
    assert payload["items"][0]["dataset_id"].endswith("beta")
    assert payload["items"][0]["rank"] == 1
