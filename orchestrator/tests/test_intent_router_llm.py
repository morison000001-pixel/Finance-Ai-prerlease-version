import json
from typing import Any, Dict, List

import pytest

from orchestrator.intent_router_llm import IntentRouterLLM, LLMIntentResponse


class _FakeResponse:
    def __init__(self, payload: Dict[str, Any]):
        self._payload = payload

    def raise_for_status(self) -> None:  # pragma: no cover - nothing to raise in tests
        return

    def json(self) -> Dict[str, Any]:
        return self._payload


class _FakeClient:
    def __init__(self, responses: List[Dict[str, Any]]):
        self._responses = list(responses)
        self.calls: List[Dict[str, Any]] = []

    def post(self, url: str, headers: Dict[str, str], json: Dict[str, Any]) -> _FakeResponse:  # type: ignore[override]
        if not self._responses:
            raise AssertionError("Unexpected extra LLM invocation")
        self.calls.append({"url": url, "headers": headers, "json": json})
        return _FakeResponse(self._responses.pop(0))


@pytest.fixture(autouse=True)
def _configure_env(monkeypatch):
    monkeypatch.setenv("AI_INTENT_LLM_ENDPOINT", "https://fake-llm.local")
    monkeypatch.setenv("AI_INTENT_LLM_API_KEY", "test-key")
    monkeypatch.setenv("AI_INTENT_LLM_MODEL", "fake-model")
    yield


def _payload_from_content(content: str) -> Dict[str, Any]:
    return {
        "choices": [
            {
                "message": {
                    "content": content,
                }
            }
        ]
    }


def test_classifier_returns_none_on_invalid_json(monkeypatch):
    client = _FakeClient([
        _payload_from_content("not json"),
        _payload_from_content("still not json"),
    ])
    router = IntentRouterLLM(client=client)

    result = router.classify("run a backtest on sol")
    assert result is None
    assert len(client.calls) == 2


def test_classifier_attempts_second_pass_when_missing_symbol():
    first_content = json.dumps({
        "intent": "Backtest",
        "confidence": 0.42,
        "entities": {},
    })
    second_content = json.dumps({
        "intent": "Backtest",
        "confidence": 0.81,
        "entities": {
            "symbol": "SOLUSDT",
            "timeframe": "1h",
        },
    })
    client = _FakeClient([
        _payload_from_content(first_content),
        _payload_from_content(second_content),
    ])
    router = IntentRouterLLM(client=client)

    response = router.classify("Give me a 1h SOLUSDT backtest for the last 90d")
    assert isinstance(response, LLMIntentResponse)
    assert response.intent == "Backtest"
    assert response.entities["symbol"] == "SOLUSDT"
    assert response.entities["timeframe"] == "1h"
    assert response.confidence == pytest.approx(0.81)
    assert len(client.calls) == 2


def test_classifier_discards_unknown_intent(monkeypatch):
    payload = _payload_from_content(json.dumps({
        "intent": "unsupported",
        "confidence": 0.73,
        "entities": {},
    }))
    client = _FakeClient([payload, payload])
    router = IntentRouterLLM(client=client)

    response = router.classify("help me")
    assert response is None
    assert len(client.calls) == 2
