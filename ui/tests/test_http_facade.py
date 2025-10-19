from pathlib import Path

import pytest
from fastapi.testclient import TestClient

try:
    import duckdb  # type: ignore  # noqa: F401
except Exception:  # pragma: no cover - skip tests when duckdb unavailable
    duckdb = None  # type: ignore

from analytics import ingest_trade_csv

from ml.insights import reset_insight_singletons
from ui.http_facade import app


client = TestClient(app)


def test_list_charts_returns_envelope():
    response = client.get("/charts")
    assert response.status_code == 200
    payload = response.json()

    assert "metadata" in payload
    assert payload.get("count") == len(payload.get("datasets", []))
    assert payload["metadata"].get("flags", {}).get("resource") == "charts"
    assert "artifacts" in payload
    assert isinstance(payload["artifacts"].get("dashboards", []), list)


def test_chart_details_returns_envelope():
    listing = client.get("/charts").json()
    datasets = listing.get("datasets", [])
    if not datasets:
        return  # nothing to validate against

    dataset_id = datasets[0]["id"]
    detail_response = client.get(f"/charts/{dataset_id}")
    assert detail_response.status_code == 200

    detail = detail_response.json()
    assert detail["dataset"]["id"] == dataset_id
    assert detail["metadata"].get("flags", {}).get("dataset_id") == dataset_id


def test_chart_indicator_stats_returns_leaderboard():
    listing = client.get("/charts").json()
    datasets = listing.get("datasets", [])
    if not datasets:
        return

    dataset = next((item for item in datasets if item.get("trade_csv_url")), None)
    if dataset is None:
        return

    dataset_id = dataset["id"]
    response = client.get(f"/charts/{dataset_id}/indicators")
    assert response.status_code == 200

    payload = response.json()
    assert payload["dataset_id"] == dataset_id
    assert payload["count"] == len(payload.get("indicators", []))
    if payload["indicators"]:
        sample = payload["indicators"][0]
        assert "id" in sample and "label" in sample
        assert "win_rate" in sample


def test_chart_summary_returns_stats():
    listing = client.get("/charts").json()
    datasets = listing.get("datasets", [])
    if not datasets:
        return

    dataset_id = datasets[0]["id"]
    response = client.get(f"/charts/{dataset_id}/summary")
    assert response.status_code == 200

    payload = response.json()
    assert payload["dataset_id"] == dataset_id
    summary = payload.get("summary", {})
    assert "bars" in summary and "entries" in summary
    assert summary.get("bars") >= 0


def test_chart_signals_endpoint_returns_structure():
    listing = client.get("/charts").json()
    datasets = listing.get("datasets", [])
    if not datasets:
        return

    dataset = datasets[0]
    dataset_id = dataset["id"]

    response = client.get(f"/charts/{dataset_id}/signals")
    assert response.status_code == 200

    payload = response.json()
    assert payload["dataset_id"] == dataset_id
    assert "status" in payload
    assert isinstance(payload.get("cards", []), list)
    if payload["status"] == "ready":
        latest = payload.get("latest_trade") or {}
        assert "side" in latest
        confidence = payload.get("confidence") or {}
        assert "label" in confidence


def test_trade_json_export_endpoint():
    listing = client.get("/charts").json()
    datasets = listing.get("datasets", [])
    if not datasets:
        return

    dataset = next((item for item in datasets if item.get("trade_csv_url")), None)
    if dataset is None:
        return

    dataset_id = dataset["id"]
    response = client.get(f"/charts/{dataset_id}/trades.json?limit=10")
    if response.status_code == 404:
        return
    assert response.status_code == 200
    payload = response.json()
    assert payload["dataset_id"] == dataset_id
    assert "data" in payload
    if payload["data"]:
        row = payload["data"][0]
        assert isinstance(row, dict)


def test_chart_json_export_endpoint():
    listing = client.get("/charts").json()
    datasets = listing.get("datasets", [])
    if not datasets:
        return

    dataset_id = datasets[0]["id"]
    response = client.get(f"/charts/{dataset_id}/chart.json?limit=5")
    if response.status_code == 404:
        return
    assert response.status_code == 200
    payload = response.json()
    assert payload["dataset_id"] == dataset_id
    assert "data" in payload
    if payload["data"]:
        assert isinstance(payload["data"][0], dict)


def test_indicator_combination_insights_endpoint(monkeypatch):
    sample_dir = Path(__file__).resolve().parents[3] / "ml" / "tests" / "data"
    monkeypatch.setenv("AI_FEATURE_ANALYSIS_PATH", str(sample_dir / "sample_feature_analysis.json"))
    monkeypatch.setenv("AI_TRAINING_REPORT_PATH", str(sample_dir / "sample_training_report.json"))
    reset_insight_singletons()

    try:
        response = client.get("/insights/indicator-combinations?symbol=SOLUSDT&timeframe=1m&top_n=2&min_support=0")
        assert response.status_code == 200
        payload = response.json()
        assert payload["symbol"] == "SOLUSDT"
        assert payload["timeframe"] == "1m"
        assert "combinations" in payload
        if payload["combinations"]:
            first = payload["combinations"][0]
            assert "features" in first
            assert first["features"]
        explanations = payload.get("explanations", {})
        assert "feature_rank" in explanations
    finally:
        reset_insight_singletons()


@pytest.mark.skipif(duckdb is None, reason="duckdb not importable")
def test_portfolio_heatmap_endpoint(monkeypatch, tmp_path):
    store_path = tmp_path / "feature_store.duckdb"

    csv_alpha = tmp_path / "solana_scalper_SOLUSDT_1h_alpha.csv"
    csv_beta = tmp_path / "solana_scalper_SOLUSDT_1h_beta.csv"
    csv_gamma = tmp_path / "solana_scalper_SOLUSDT_4h_gamma.csv"

    csv_alpha.write_text(
        """trade_id,entry_time_iso,exit_time_iso,gross_return_pct,net_return_pct,is_profitable
1,2025-01-01T00:00:00+00:00,2025-01-01T00:30:00+00:00,1.8,1.7,1
2,2025-01-01T01:00:00+00:00,2025-01-01T01:20:00+00:00,1.2,1.1,1
""",
        encoding="utf-8",
    )
    csv_beta.write_text(
        """trade_id,entry_time_iso,exit_time_iso,gross_return_pct,net_return_pct,is_profitable
1,2025-01-02T00:00:00+00:00,2025-01-02T00:45:00+00:00,0.6,0.5,1
2,2025-01-02T01:00:00+00:00,2025-01-02T01:45:00+00:00,-0.4,-0.5,0
""",
        encoding="utf-8",
    )
    csv_gamma.write_text(
        """trade_id,entry_time_iso,exit_time_iso,gross_return_pct,net_return_pct,is_profitable
1,2025-01-03T00:00:00+00:00,2025-01-03T04:00:00+00:00,2.0,1.9,1
2,2025-01-03T04:00:00+00:00,2025-01-03T08:00:00+00:00,1.8,1.7,1
""",
        encoding="utf-8",
    )

    ingest_trade_csv(csv_alpha, store_path)
    ingest_trade_csv(csv_beta, store_path)
    ingest_trade_csv(csv_gamma, store_path)

    monkeypatch.setenv("AI_FEATURE_STORE_PATH", str(store_path))

    response = client.get("/analytics/portfolio-heatmap?min_trades=0")
    assert response.status_code == 200

    payload = response.json()
    assert payload["count"] >= 2
    assert payload["summary"]["runs_total"] == 3
    assert payload["summary"]["trades_total"] == 6

    buckets = {(item["symbol"], item["timeframe"]): item for item in payload["items"]}
    assert ("SOLUSDT", "1h") in buckets
    assert ("SOLUSDT", "4h") in buckets

    one_hour = buckets[("SOLUSDT", "1h")]
    assert one_hour["run_count"] == 2
    assert one_hour["trades_total"] == 4
    assert one_hour["expectancy_best"] >= one_hour["expectancy_avg"]

    four_hour = buckets[("SOLUSDT", "4h")]
    assert four_hour["run_count"] == 1
    assert four_hour["trades_total"] == 2


@pytest.mark.skipif(duckdb is None, reason="duckdb not importable")
def test_symbol_timeframe_summary_endpoint(monkeypatch, tmp_path):
    store_path = tmp_path / "feature_store.duckdb"

    csv_alpha = tmp_path / "solana_scalper_SOLUSDT_1h_alpha.csv"
    csv_beta = tmp_path / "solana_scalper_SOLUSDT_4h_beta.csv"

    csv_alpha.write_text(
        """trade_id,entry_time_iso,exit_time_iso,gross_return_pct,net_return_pct,is_profitable
1,2025-01-01T00:00:00+00:00,2025-01-01T00:30:00+00:00,1.5,1.4,1
2,2025-01-01T01:00:00+00:00,2025-01-01T01:20:00+00:00,1.1,1.0,1
""",
        encoding="utf-8",
    )
    csv_beta.write_text(
        """trade_id,entry_time_iso,exit_time_iso,gross_return_pct,net_return_pct,is_profitable
1,2025-01-02T00:00:00+00:00,2025-01-02T02:00:00+00:00,0.8,0.7,1
2,2025-01-02T03:00:00+00:00,2025-01-02T05:00:00+00:00,-0.2,-0.3,0
""",
        encoding="utf-8",
    )

    ingest_trade_csv(csv_alpha, store_path)
    ingest_trade_csv(csv_beta, store_path)

    monkeypatch.setenv("AI_FEATURE_STORE_PATH", str(store_path))

    response = client.get("/analytics/symbol/SOLUSDT/timeframe-summary?min_trades=0")
    assert response.status_code == 200

    payload = response.json()
    assert payload["symbol"] == "SOLUSDT"
    assert payload["count"] == 2

    items = {item["timeframe"]: item for item in payload["items"]}
    assert "1h" in items
    assert "4h" in items
    assert items["1h"]["expectancy"] >= items["4h"]["expectancy"] - 1
