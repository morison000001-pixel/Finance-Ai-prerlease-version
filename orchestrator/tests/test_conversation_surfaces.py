from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from orchestrator.conversation.api import app
from orchestrator.dashboard_client import ChartDataset
from orchestrator.surfaces import DashboardSurface, SurfaceUnavailable
from ml.insights import IndicatorCombination


client = TestClient(app)


def _surface_payload() -> DashboardSurface:
    dataset = ChartDataset(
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
    combination = IndicatorCombination(
        features=("ema_fast", "rsi"),
        score=0.74,
        metrics={"f1_positive": 0.81},
        rationale="High precision",
    )
    return DashboardSurface(
        dataset=dataset,
        summary={"bars": 100},
        signals={"status": "ready"},
        indicator_stats={"count": 2, "indicators": []},
        indicator_combinations=[combination],
        explanations={"feature_rank": []},
        feature_store={"indicator_leaderboard": []},
        meta={"base_url": "https://facade.example"},
        errors=[],
    )


def test_latest_dashboard_surface_endpoint(monkeypatch):
    surface = _surface_payload()
    monkeypatch.setattr("orchestrator.conversation.api.build_dashboard_surface", lambda **kwargs: surface)

    response = client.get("/v1/surfaces/dashboards/latest")
    assert response.status_code == 200
    payload = response.json()
    assert payload["dataset_id"] == surface.dataset.dataset_id
    assert payload["indicator_combinations"][0]["features"] == ["ema_fast", "rsi"]


def test_dashboard_surface_endpoint_handles_errors(monkeypatch):
    def _raise(**kwargs):
        raise SurfaceUnavailable("not found", status_code=404)

    monkeypatch.setattr("orchestrator.conversation.api.build_dashboard_surface", _raise)

    response = client.get("/v1/surfaces/dashboards/missing")
    assert response.status_code == 404


def test_dashboard_surface_endpoint_passes_parameters(monkeypatch):
    captured = {}
    surface = _surface_payload()

    def _capture(**kwargs):
        captured.update(kwargs)
        return surface

    monkeypatch.setattr("orchestrator.conversation.api.build_dashboard_surface", _capture)

    response = client.get(
        "/v1/surfaces/dashboards/demo?symbol=SOLUSDT&timeframe=1h&top_n=4&min_support=2&min_trades=11"
    )
    assert response.status_code == 200
    assert captured["dataset_id"] == "demo"
    assert captured["symbol"] == "SOLUSDT"
    assert captured["timeframe"] == "1h"
    assert captured["top_n"] == 4
    assert captured["min_support"] == 2
    assert captured["min_trades"] == 11