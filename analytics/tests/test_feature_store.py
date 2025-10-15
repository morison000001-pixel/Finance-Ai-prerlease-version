from datetime import timezone
from pathlib import Path

import pytest

try:
    import duckdb  # type: ignore  # noqa: F401
except Exception:  # pragma: no cover - test skip guard
    duckdb = None  # type: ignore

from analytics.feature_store import (
    FeatureStoreUnavailable,
    ingest_trade_csv,
    list_indicator_leaderboard,
    list_portfolio_heatmap,
    list_trade_metrics,
)


SAMPLE_CSV = """trade_id,entry_time_iso,exit_time_iso,gross_return_pct,net_return_pct,is_profitable,close
1,2025-01-01T00:00:00+00:00,2025-01-01T01:00:00+00:00,1.2,1.0,1,15.0
2,2025-01-01T01:00:00+00:00,2025-01-01T02:30:00+00:00,-0.8,-0.9,0,14.5
3,2025-01-01T02:30:00+00:00,2025-01-01T03:00:00+00:00,0.5,0.4,,13.9
"""


@pytest.mark.skipif(duckdb is None, reason="duckdb not importable")
def test_ingest_and_list_metrics(tmp_path):
    csv_path = tmp_path / "solana_scalper_trades_SOLUSDT_1h_demo.csv"
    csv_path.write_text(SAMPLE_CSV, encoding="utf-8")

    store_path = tmp_path / "feature_store.duckdb"
    record = ingest_trade_csv(csv_path, store_path)

    assert record.dataset_id == "solana_scalper_trades_SOLUSDT_1h_demo"
    assert record.symbol == "SOLUSDT"
    assert record.trades_total == 3
    assert record.wins == 2  # third trade inferred as win because gross >= 0
    assert pytest.approx(record.win_rate, rel=1e-6) == 2 / 3
    assert record.hold_minutes_avg is not None

    records = list_trade_metrics(store_path, limit=5)
    assert len(records) == 1
    fetched = records[0]
    assert fetched.dataset_id == record.dataset_id
    assert fetched.trades_total == 3
    assert fetched.losses == 1
    assert fetched.tags["file_name"] == csv_path.name
    assert fetched.ingested_at.tzinfo is not None
    assert fetched.ingested_at.tzinfo.utcoffset(fetched.ingested_at) == timezone.utc.utcoffset(fetched.ingested_at)


@pytest.mark.skipif(duckdb is None, reason="duckdb not importable")
def test_feature_store_unavailable(monkeypatch, tmp_path):
    csv_path = tmp_path / "sample.csv"
    csv_path.write_text(SAMPLE_CSV, encoding="utf-8")

    monkeypatch.delenv("AI_FEATURE_STORE_PATH", raising=False)
    with pytest.raises(FeatureStoreUnavailable):
        list_trade_metrics(store_path=None)

    monkeypatch.setenv("AI_FEATURE_STORE_PATH", str(tmp_path / "store.duckdb"))
    ingest_trade_csv(csv_path)
    metrics = list_trade_metrics()
    assert metrics


@pytest.mark.skipif(duckdb is None, reason="duckdb not importable")
def test_indicator_leaderboard_orders_by_expectancy(tmp_path):
    store_path = tmp_path / "feature_store.duckdb"

    csv_top = tmp_path / "solana_scalper_SOLUSDT_1h_alpha.csv"
    csv_mid = tmp_path / "solana_scalper_SOLUSDT_1h_beta.csv"
    csv_other = tmp_path / "solana_scalper_SOLUSDT_4h_gamma.csv"

    csv_top.write_text(
        """trade_id,entry_time_iso,exit_time_iso,gross_return_pct,net_return_pct,is_profitable
1,2025-01-01T00:00:00+00:00,2025-01-01T00:30:00+00:00,2.5,2.3,1
2,2025-01-01T01:00:00+00:00,2025-01-01T01:20:00+00:00,1.0,0.9,1
""",
        encoding="utf-8",
    )
    csv_mid.write_text(
        """trade_id,entry_time_iso,exit_time_iso,gross_return_pct,net_return_pct,is_profitable
1,2025-01-02T00:00:00+00:00,2025-01-02T00:45:00+00:00,0.5,0.4,1
2,2025-01-02T01:00:00+00:00,2025-01-02T01:45:00+00:00,-0.4,-0.5,0
""",
        encoding="utf-8",
    )
    csv_other.write_text(
        """trade_id,entry_time_iso,exit_time_iso,gross_return_pct,net_return_pct,is_profitable
1,2025-01-03T00:00:00+00:00,2025-01-03T04:00:00+00:00,1.8,1.7,1
2,2025-01-03T04:00:00+00:00,2025-01-03T08:00:00+00:00,1.6,1.4,1
""",
        encoding="utf-8",
    )

    ingest_trade_csv(csv_mid, store_path)
    ingest_trade_csv(csv_top, store_path)
    ingest_trade_csv(csv_other, store_path)

    leaderboard = list_indicator_leaderboard(store_path, per_group=2, min_trades=0)
    assert len(leaderboard) == 3

    first = leaderboard[0]
    second = leaderboard[1]
    third = leaderboard[2]

    assert first.timeframe == "1h"
    assert first.rank == 1
    assert second.rank == 2
    assert third.timeframe == "4h"
    assert third.rank == 1

    scoped = list_indicator_leaderboard(store_path, per_group=1, symbol="SOLUSDT", timeframe="1h", min_trades=0)
    assert len(scoped) == 1
    assert scoped[0].dataset_id.endswith("alpha")


@pytest.mark.skipif(duckdb is None, reason="duckdb not importable")
def test_portfolio_heatmap_aggregates_runs(tmp_path):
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

    records = list_portfolio_heatmap(store_path, min_trades=0)
    assert len(records) == 2

    by_bucket = {(record.symbol, record.timeframe): record for record in records}
    assert ("SOLUSDT", "1h") in by_bucket
    assert ("SOLUSDT", "4h") in by_bucket

    one_hour = by_bucket[("SOLUSDT", "1h")]
    assert one_hour.run_count == 2
    assert one_hour.trades_total == 4
    assert pytest.approx(one_hour.expectancy_best, rel=1e-6) == 1.5
    assert pytest.approx(one_hour.expectancy_avg, rel=1e-6) == 0.8
    assert pytest.approx(one_hour.win_rate_avg, rel=1e-6) == 0.75

    four_hour = by_bucket[("SOLUSDT", "4h")]
    assert four_hour.run_count == 1
    assert four_hour.trades_total == 2
    assert pytest.approx(four_hour.expectancy_best, rel=1e-6) == 1.9
    assert pytest.approx(four_hour.expectancy_avg, rel=1e-6) == 1.9
    assert pytest.approx(four_hour.win_rate_avg, rel=1e-6) == 1.0


@pytest.mark.skipif(duckdb is None, reason="duckdb not importable")
def test_portfolio_heatmap_aggregates_runs(tmp_path):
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

    records = list_portfolio_heatmap(store_path, min_trades=0)
    assert len(records) == 2

    first = records[0]
    second = records[1]

    assert first.symbol == "SOLUSDT"
    assert first.timeframe == "1h"
    assert first.run_count == 2
    assert first.trades_total == 4
    assert pytest.approx(first.expectancy_best, rel=1e-6) == 1.5
    assert pytest.approx(first.expectancy_avg, rel=1e-6) == 0.8
    assert pytest.approx(first.win_rate_avg, rel=1e-6) == 0.75

    assert second.symbol == "SOLUSDT"
    assert second.timeframe == "4h"
    assert second.run_count == 1
    assert second.trades_total == 2
    assert pytest.approx(second.expectancy_best, rel=1e-6) == 1.9
    assert pytest.approx(second.expectancy_avg, rel=1e-6) == 1.9
    assert pytest.approx(second.win_rate_avg, rel=1e-6) == 1.0

    scoped = list_portfolio_heatmap(store_path, symbol="SOLUSDT", timeframe="4h", min_trades=0)
    assert len(scoped) == 1
    assert scoped[0].run_count == 1