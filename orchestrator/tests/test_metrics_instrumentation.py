from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from orchestrator.conversation.api import app
from orchestrator.guardrails import GuardrailViolation
from orchestrator.metrics import (
    get_registry,
    instrument_prompt,
)


@pytest.fixture(name="registry")
def _registry_fixture():
    return get_registry()


def _sample_value(registry, name: str, labels: dict[str, str] | None = None) -> float:
    value = registry.get_sample_value(name, labels=labels or {})
    return float(value) if value is not None else 0.0


def test_instrument_prompt_tracks_success_metrics(registry):
    @instrument_prompt
    def sample_prompt(*, execute: bool = False):
        return {"status": "ok"}

    labels_false = {"execute": "false"}
    before_total = _sample_value(
        registry,
        "orchestrator_prompt_requests_total",
        labels_false,
    )
    before_duration = _sample_value(
        registry,
        "orchestrator_prompt_duration_seconds_count",
        labels_false,
    )

    result = sample_prompt(execute=False)

    after_total = _sample_value(
        registry,
        "orchestrator_prompt_requests_total",
        labels_false,
    )
    after_duration = _sample_value(
        registry,
        "orchestrator_prompt_duration_seconds_count",
        labels_false,
    )

    assert result == {"status": "ok"}
    assert after_total >= before_total + 1.0
    assert after_duration >= before_duration + 1.0


def test_instrument_prompt_tracks_failures_and_guardrails(registry):
    @instrument_prompt
    def failing_prompt(*, execute: bool = True):
        raise GuardrailViolation(code="UnitTestGuardrail", message="blocked")

    failure_labels = {"type": "GuardrailViolation"}
    guardrail_labels = {"code": "UnitTestGuardrail"}

    before_failures = _sample_value(
        registry,
        "orchestrator_prompt_failures_total",
        failure_labels,
    )
    before_guardrails = _sample_value(
        registry,
        "orchestrator_guardrail_violations_total",
        guardrail_labels,
    )

    with pytest.raises(GuardrailViolation):
        failing_prompt(execute=True)

    after_failures = _sample_value(
        registry,
        "orchestrator_prompt_failures_total",
        failure_labels,
    )
    after_guardrails = _sample_value(
        registry,
        "orchestrator_guardrail_violations_total",
        guardrail_labels,
    )

    assert after_failures >= before_failures + 1.0
    assert after_guardrails >= before_guardrails + 1.0


def test_metrics_endpoint_returns_prometheus_payload():
    client = TestClient(app)

    response = client.get("/metrics")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain; version=0.0.4")
    assert "orchestrator_prompt_requests_total" in response.text