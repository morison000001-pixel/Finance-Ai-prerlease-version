from __future__ import annotations

from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from orchestrator.conversation.api import app
from orchestrator.indicator_registry import IndicatorDefinition
from orchestrator.signal_execution import (
    SignalExecutionError,
    SignalExecutionJob,
    submit_signal_execution,
)
from orchestrator.ta4j_client import SignalExecutionResponsePayload, Ta4jServiceError


client = TestClient(app)


class _RegistryStub:
    def __init__(self, indicator: IndicatorDefinition) -> None:
        self._indicator = indicator

    def get(self, indicator_id: str) -> IndicatorDefinition:
        if indicator_id != self._indicator.id:
            raise KeyError(indicator_id)
        return self._indicator


def _build_indicator() -> IndicatorDefinition:
    return IndicatorDefinition(
        id="ta.sma_cross.v1",
        name="تقاطع میانگین متحرک",
        category="trend",
        description="تشخیص تغییر روند با استفاده از تقاطع SMA نمایی سه‌گانه.",
        ta4j_class="ai.finance.ta4j.service.indicators.SmaCrossV1",
        package="ai.finance.ta4j.service.indicators",
        inputs=[],
        parameters={},
        supported_timeframes=["1h", "4h", "1d"],
        tags=["trend", "momentum", "swing"],
        constructors=[],
    )


def test_submit_signal_execution_publishes_event(monkeypatch):
    indicator = _build_indicator()
    registry = _RegistryStub(indicator)

    monkeypatch.setattr("orchestrator.signal_execution.load_registry", lambda: registry)

    published_payloads = []

    def fake_publish(payload):
        published_payloads.append(payload)
        return True

    monkeypatch.setattr("orchestrator.signal_execution.publish_event", fake_publish)

    def fake_request_signal_execution(request_payload, **_):
        assert request_payload.indicator_id == indicator.id
        assert request_payload.symbol == "BTCUSDT"
        return SignalExecutionResponsePayload(job_id="job-123", status="accepted")

    monkeypatch.setattr(
        "orchestrator.signal_execution.request_signal_execution",
        fake_request_signal_execution,
    )

    job = submit_signal_execution(
        indicator_id=indicator.id,
        symbol="BTCUSDT",
        timeframe="1H",
        parameters={"fast": 9},
        conversation_id="conv-1",
        user_id="user-1",
    )

    assert job.job_id == "job-123"
    assert job.status == "accepted"
    assert job.parameters == {"fast": 9}
    assert job.metadata["name"] == indicator.name
    assert published_payloads
    event = published_payloads[0]
    assert event["type"] == "signals.execution.requested"
    assert event["payload"]["conversation_id"] == "conv-1"
    assert event["payload"]["user_id"] == "user-1"
    assert event["payload"]["metadata"]["ta4j_class"] == indicator.ta4j_class


def test_submit_signal_execution_handles_missing_indicator(monkeypatch):
    monkeypatch.setattr(
        "orchestrator.signal_execution.load_registry",
        lambda: _RegistryStub(_build_indicator()),
    )

    with pytest.raises(SignalExecutionError) as exc:
        submit_signal_execution(
            indicator_id="does.not.exist",
            symbol="BTCUSDT",
            timeframe="1H",
        )
    assert exc.value.status_code == 404


def test_submit_signal_execution_bubbles_service_error(monkeypatch):
    indicator = _build_indicator()
    monkeypatch.setattr("orchestrator.signal_execution.load_registry", lambda: _RegistryStub(indicator))

    monkeypatch.setattr(
        "orchestrator.signal_execution.request_signal_execution",
        lambda *args, **kwargs: (_ for _ in ()).throw(Ta4jServiceError("down")),
    )

    with pytest.raises(SignalExecutionError) as exc:
        submit_signal_execution(
            indicator_id=indicator.id,
            symbol="BTCUSDT",
            timeframe="1H",
        )
    assert exc.value.status_code == 503


def test_signal_execution_endpoint_returns_job(monkeypatch):
    requested_at = datetime(2025, 1, 1, tzinfo=UTC)
    job = SignalExecutionJob(
        job_id="job-789",
        status="accepted",
        indicator_id="ta.sma_cross.v1",
        symbol="BTCUSDT",
        timeframe="1H",
        parameters={"fast": 9},
        requested_at=requested_at,
        event_published=True,
        metadata={"name": "تقاطع میانگین متحرک"},
    )

    monkeypatch.setattr("orchestrator.conversation.api.submit_signal_execution", lambda **_: job)

    response = client.post(
        "/v1/signals/execute",
        json={
            "indicatorId": job.indicator_id,
            "symbol": job.symbol,
            "timeframe": job.timeframe,
            "parameters": job.parameters,
        },
    )

    assert response.status_code == 202
    payload = response.json()
    assert payload["jobId"] == "job-789"
    assert payload["eventPublished"] is True
    assert payload["metadata"]["name"] == "تقاطع میانگین متحرک"


def test_signal_execution_endpoint_propagates_errors(monkeypatch):
    monkeypatch.setattr(
        "orchestrator.conversation.api.submit_signal_execution",
        lambda **_: (_ for _ in ()).throw(SignalExecutionError("missing", status_code=404)),
    )

    response = client.post(
        "/v1/signals/execute",
        json={
            "indicatorId": "ta.unknown",
            "symbol": "BTCUSDT",
            "timeframe": "1H",
        },
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "missing"
