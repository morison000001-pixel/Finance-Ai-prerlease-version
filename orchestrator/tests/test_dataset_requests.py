from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from orchestrator.conversation.api import app
from orchestrator.conversation.models import DatasetProvider
from orchestrator.dataset_requests import DatasetRequestError, submit_dataset_request

client = TestClient(app)


def test_submit_dataset_request_publishes_event(monkeypatch):
    published = []

    def fake_publish(payload):
        published.append(payload)
        return True

    monkeypatch.setattr("orchestrator.dataset_requests.publish_event", fake_publish)

    result = submit_dataset_request(
        provider=DatasetProvider.BINANCE,
        symbol="SOLUSDT",
        timeframe="1m",
        start="2024-01-01",
        end="2024-01-31",
        options={"interval": "1m"},
        conversation_id="conv-42",
        user_id="user-99",
    )

    assert result.request_id.startswith("ds-")
    assert result.event_published is True
    assert result.symbol == "SOLUSDT"
    assert result.metadata["requested_at"].startswith("202")
    assert published
    payload = published[0]["payload"]
    assert payload["provider"] == "binance"
    assert payload["conversation_id"] == "conv-42"
    assert payload["user_id"] == "user-99"


def test_submit_dataset_request_validates_boundaries(monkeypatch):
    monkeypatch.setattr(
        "orchestrator.dataset_requests.publish_event",
        lambda payload: True,
    )

    with pytest.raises(DatasetRequestError):
        submit_dataset_request(
            provider=DatasetProvider.BINANCE,
            symbol="BTCUSDT",
            timeframe="1h",
            start="2024-02-01",
            end="2024-01-01",
        )


def test_dataset_request_endpoint_returns_response(monkeypatch):
    def fake_submit(**kwargs):
        return type("Result", (), {
            "request_id": "ds-123",
            "event_published": True,
            "provider": DatasetProvider.BINANCE,
            "symbol": "BTCUSDT",
            "timeframe": "1h",
            "start": "2024-01-01",
            "end": "2024-01-31",
            "metadata": {"requested_at": "2024-01-01T00:00:00Z"},
        })()

    monkeypatch.setattr("orchestrator.conversation.api.submit_dataset_request", fake_submit)

    response = client.post(
        "/v1/datasets/request",
        json={
            "provider": "binance",
            "symbol": "BTCUSDT",
            "timeframe": "1h",
            "start": "2024-01-01",
            "end": "2024-01-31",
        },
    )

    assert response.status_code == 202
    payload = response.json()
    assert payload["requestId"] == "ds-123"
    assert payload["eventPublished"] is True
    assert payload["provider"] == "binance"


def test_dataset_request_endpoint_propagates_errors(monkeypatch):
    monkeypatch.setattr(
        "orchestrator.conversation.api.submit_dataset_request",
        lambda **_: (_ for _ in ()).throw(DatasetRequestError("invalid", status_code=422)),
    )

    response = client.post(
        "/v1/datasets/request",
        json={
            "provider": "binance",
            "symbol": "BTCUSDT",
            "timeframe": "1h",
            "start": "2024-01-01",
            "end": "2024-01-31",
        },
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "invalid"
