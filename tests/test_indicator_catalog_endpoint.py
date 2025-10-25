from __future__ import annotations

from unittest.mock import patch

from fastapi.testclient import TestClient  # type: ignore

from orchestrator.conversation.api import app
from orchestrator.ta4j_client import Ta4jServiceError


def test_indicator_explorer_endpoint_returns_snapshot() -> None:
    snapshot = {
        "updatedAt": "2025-10-24T12:00:00Z",
        "datasetVersion": "mock-2024.04",
        "indicators": [
            {
                "id": "ta.sma_cross.v1",
                "name": "تقاطع میانگین متحرک",
                "category": "روند",
                "description": "سیگنال تشخیص تغییر روند",
                "defaultTimeframes": ["1H", "4H"],
                "signalTypes": ["bullish_breakout"],
                "tags": ["trend"],
                "availability": "stable",
                "dataset": "ohlcv.core",
            }
        ],
        "strategies": [
            {
                "id": "strategy.swing_guard.v1",
                "name": "سویینگ گارد",
                "description": "ترکیب SMA و فیوژن",
                "indicators": ["ta.sma_cross.v1", "fusion.signal_matrix.v1"],
                "targetMarket": "کریپتو",
                "riskLevel": "medium",
                "performance": {
                    "cagr": 0.25,
                    "maxDrawdown": -0.1,
                    "sharpe": 1.7,
                    "sampleSize": 200,
                    "timeframe": "2022-2024",
                },
                "tags": ["swing"],
            }
        ],
    }

    with patch("orchestrator.conversation.api.fetch_indicator_catalog", return_value=snapshot):
        client = TestClient(app)
        response = client.get("/v1/indicators/explore", params={"category": "روند"})

    assert response.status_code == 200
    payload = response.json()
    assert payload["updatedAt"] == "2025-10-24T12:00:00Z"
    assert payload["indicators"][0]["defaultTimeframes"] == ["1H", "4H"]
    assert payload["strategies"][0]["performance"]["maxDrawdown"] == -0.1


def test_indicator_explorer_endpoint_handles_service_error() -> None:
    with patch(
        "orchestrator.conversation.api.fetch_indicator_catalog",
        side_effect=Ta4jServiceError("ta4j-service unavailable"),
    ):
        client = TestClient(app)
        response = client.get("/v1/indicators/explore")

    assert response.status_code == 503
    assert response.json()["detail"] == "ta4j-service unavailable"
