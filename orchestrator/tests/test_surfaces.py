from datetime import datetime, timezone

import pytest

from analytics.feature_store import (
    IndicatorLeaderboardRecord,
    PortfolioHeatmapRecord,
    SymbolTimeframeSummaryRecord,
)
from orchestrator.dashboard_client import ChartDataset
from orchestrator.surfaces import build_dashboard_surface, SurfaceUnavailable
from ml.insights import IndicatorCombination


def _sample_dataset() -> ChartDataset:
    return ChartDataset(
        dataset_id="solana_scalper_SOLUSDT_1h_demo",
        dashboard_url="https://facade.example/?dataset=solana_scalper_SOLUSDT_1h_demo.csv",
        chart_csv_url="https://facade.example/static/solana_scalper_SOLUSDT_1h_demo.csv",
        trade_csv_url="https://facade.example/static/solana_scalper_SOLUSDT_1h_demo_trades.csv",
        png_url="https://facade.example/charts/solana_scalper_SOLUSDT_1h_demo/download.png",
        svg_url="https://facade.example/charts/solana_scalper_SOLUSDT_1h_demo/download.svg",
        last_modified="2025-10-18T00:00:00+00:00",
        chart_name="solana_scalper_SOLUSDT_1h_demo.csv",
        trade_name="solana_scalper_SOLUSDT_1h_demo_trades.csv",
    )


class _FakeRecommender:
    def __init__(self, combinations: list[IndicatorCombination]) -> None:
        self._combinations = combinations

    def recommend(self, **_: object) -> list[IndicatorCombination]:
        return self._combinations


class _FakeExplainability:
    def signal_explanations(self) -> dict[str, object]:
        return {"feature_rank": []}


def test_build_dashboard_surface_combines_sources(monkeypatch, tmp_path):
    dataset = _sample_dataset()
    combination = IndicatorCombination(
        features=("ema_fast", "rsi"),
        score=0.74,
        metrics={"f1_positive": 0.81},
        rationale="High precision",
    )

    monkeypatch.setattr("orchestrator.surfaces.get_facade_base_url", lambda: "https://facade.example")
    monkeypatch.setattr("orchestrator.surfaces.fetch_latest_dataset", lambda base_url: dataset)
    monkeypatch.setattr(
        "orchestrator.surfaces.fetch_dataset_summary",
        lambda base_url, dataset_id: {"bars": 900, "entries": 25},
    )
    monkeypatch.setattr(
        "orchestrator.surfaces.fetch_dataset_signals",
        lambda base_url, dataset_id: {"status": "ready", "dataset_id": dataset_id},
    )
    monkeypatch.setattr(
        "orchestrator.surfaces.fetch_dataset_indicator_stats",
        lambda base_url, dataset_id: {"dataset_id": dataset_id, "count": 2, "indicators": []},
    )
    monkeypatch.setattr(
        "orchestrator.surfaces.get_indicator_combination_recommender",
        lambda: _FakeRecommender([combination]),
    )
    monkeypatch.setattr(
        "orchestrator.surfaces.get_explainability_engine",
        lambda: _FakeExplainability(),
    )

    monkeypatch.setenv("AI_FEATURE_STORE_PATH", str(tmp_path / "feature_store.duckdb"))
    ingested_at = datetime(2025, 10, 18, tzinfo=timezone.utc)

    leaderboard_record = IndicatorLeaderboardRecord(
        dataset_id="demo-dataset",
        source_path="/tmp/demo.csv",
        symbol="SOLUSDT",
        timeframe="1h",
        run_label="best",
        rank=1,
        trades_total=120,
        win_rate=0.62,
        expectancy=0.45,
        avg_return_pct=1.2,
        net_return_pct=1.05,
        hold_minutes_avg=55.0,
        ingested_at=ingested_at,
        tags={"strategy": "ema_rsi"},
    )
    timeframe_record = SymbolTimeframeSummaryRecord(
        dataset_id="demo-dataset",
        source_path="/tmp/demo.csv",
        symbol="SOLUSDT",
        timeframe="4h",
        run_label="baseline",
        trades_total=80,
        win_rate=0.58,
        expectancy=0.37,
        avg_return_pct=0.9,
        net_return_pct=0.82,
        hold_minutes_avg=180.0,
        ingested_at=ingested_at,
        tags={"strategy": "ema_rsi"},
    )
    heatmap_record = PortfolioHeatmapRecord(
        symbol="SOLUSDT",
        timeframe="1h",
        expectancy_best=0.5,
        expectancy_avg=0.31,
        win_rate_avg=0.6,
        trades_total=200,
        run_count=4,
    )

    monkeypatch.setattr(
        "orchestrator.surfaces.list_store_indicator_leaderboard",
        lambda *args, **kwargs: [leaderboard_record],
    )
    monkeypatch.setattr(
        "orchestrator.surfaces.list_symbol_timeframe_summary",
        lambda *args, **kwargs: [timeframe_record],
    )
    monkeypatch.setattr(
        "orchestrator.surfaces.list_portfolio_heatmap",
        lambda *args, **kwargs: [heatmap_record],
    )

    surface = build_dashboard_surface(top_n=3, min_support=0, min_trades=0)

    assert surface.dataset.dataset_id == dataset.dataset_id
    assert surface.summary == {"bars": 900, "entries": 25}
    assert surface.signals["status"] == "ready"
    assert surface.indicator_combinations[0].features == ("ema_fast", "rsi")
    assert surface.feature_store["indicator_leaderboard"][0]["symbol"] == "SOLUSDT"
    assert surface.feature_store["timeframe_summary"][0]["timeframe"] == "4h"
    assert surface.feature_store["portfolio_heatmap"][0]["symbol"] == "SOLUSDT"
    assert not surface.errors


def test_build_dashboard_surface_without_facade(monkeypatch):
    monkeypatch.setattr("orchestrator.surfaces.get_facade_base_url", lambda: None)
    monkeypatch.delenv("AI_FEATURE_STORE_PATH", raising=False)

    with pytest.raises(SurfaceUnavailable) as excinfo:
        build_dashboard_surface()

    assert excinfo.value.status_code == 503


def test_build_dashboard_surface_missing_dataset(monkeypatch):
    monkeypatch.setattr("orchestrator.surfaces.get_facade_base_url", lambda: "https://facade.example")
    monkeypatch.setattr("orchestrator.surfaces.fetch_dataset", lambda base_url, dataset_id: None)
    monkeypatch.delenv("AI_FEATURE_STORE_PATH", raising=False)

    with pytest.raises(SurfaceUnavailable) as excinfo:
        build_dashboard_surface(dataset_id="missing")

    assert excinfo.value.status_code == 404