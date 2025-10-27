from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from orchestrator.conversation.api import app
from orchestrator.conversation.models import BacktestKind
from orchestrator.backtest_requests import BacktestRequestError, submit_backtest_request

client = TestClient(app)


def test_submit_backtest_request_publishes_event(monkeypatch):
    published = []

    def fake_publish(payload):
        published.append(payload)
        return True

    monkeypatch.setattr("orchestrator.backtest_requests.publish_event", fake_publish)

    result = submit_backtest_request(
        kind=BacktestKind.SOLANA_SCALPER,
        symbol="SOLUSDT",
        timeframe="1m",
        lookback="90d",
        options={"mlFilter": True},
        conversation_id="conv-7",
        user_id="user-3",
    )

    assert result.request_id.startswith("bt-")
    assert result.event_published is True
    assert result.metadata["lookback"] == "90d"
    assert published
    payload = published[0]["payload"]
    assert payload["kind"] == "solana_scalper"
    assert payload["conversation_id"] == "conv-7"
    assert payload["options"]["mlFilter"] is True


def test_submit_backtest_request_requires_lookback(monkeypatch):
    monkeypatch.setattr(
        "orchestrator.backtest_requests.publish_event",
        lambda payload: True,
    )

    with pytest.raises(BacktestRequestError):
        submit_backtest_request(
            kind=BacktestKind.SOLANA_SCALPER,
            symbol="SOLUSDT",
            timeframe="1m",
        )


def test_backtest_request_endpoint_returns_response(monkeypatch):
    def fake_submit(**kwargs):
        return type("Result", (), {
            "request_id": "bt-123",
            "event_published": True,
            "kind": BacktestKind.LONG_HORIZON,
            "symbol": "SOLUSDT",
            "timeframe": "1m",
            "metadata": {"requested_at": "2024-01-01T00:00:00Z"},
        })()

    monkeypatch.setattr("orchestrator.conversation.api.submit_backtest_request", fake_submit)

    response = client.post(
        "/v1/backtests/request",
        json={
            "kind": "long_horizon",
            "symbol": "SOLUSDT",
            "timeframe": "1m",
        },
    )

    assert response.status_code == 202
    payload = response.json()
    assert payload["requestId"] == "bt-123"
    assert payload["kind"] == "long_horizon"


def test_backtest_request_endpoint_propagates_errors(monkeypatch):
    monkeypatch.setattr(
        "orchestrator.conversation.api.submit_backtest_request",
        lambda **_: (_ for _ in ()).throw(BacktestRequestError("invalid", status_code=422)),
    )

    response = client.post(
        "/v1/backtests/request",
        json={
            "kind": "solana_scalper",
            "symbol": "SOLUSDT",
            "timeframe": "1m",
        },
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "invalid"
