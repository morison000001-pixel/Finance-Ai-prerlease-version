import json
import os
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

from orchestrator.intent_router import interpret_prompt
from orchestrator.intent_router_llm import IntentRouterLLM, LLMIntentResponse


class DummyLLM(IntentRouterLLM):
    def __init__(self, response: LLMIntentResponse | None):
        super().__init__(client=MagicMock())
        self._response = response

    def enabled(self) -> bool:
        return True

    def classify(self, prompt: str) -> LLMIntentResponse | None:
        return self._response


def _read_entries(path: str) -> list[dict]:
    path_obj = Path(path)
    if not path_obj.exists():
        return []
    return [json.loads(line) for line in path_obj.read_text(encoding="utf-8").splitlines() if line]


def test_interpret_prompt_uses_llm_when_available():
    response = LLMIntentResponse(
        intent="Signal",
        confidence=0.8,
        entities={"symbol": "BTCUSDT", "timeframe": "1h"},
        clarifications=[],
    )
    router = DummyLLM(response)

    with tempfile.TemporaryDirectory() as tmpdir:
        log_path = os.path.join(tmpdir, "telemetry.jsonl")
        with patch.dict(os.environ, {"AI_INTENT_TELEMETRY_PATH": log_path}, clear=False), \
                patch("orchestrator.intent_router._get_llm_router", return_value=router):
            result = interpret_prompt("برای BTCUSDT سیگنال بده")

        assert result.intent == "Signal"
        assert result.entities["symbol"] == "BTCUSDT"
        assert result.confidence >= 0.8
        assert not result.clarifications

        entries = _read_entries(log_path)
        assert any(entry["source"] == "llm" and entry["intent"] == "Signal" for entry in entries)


def test_interpret_prompt_falls_back_when_llm_disabled():
    router = DummyLLM(None)

    with tempfile.TemporaryDirectory() as tmpdir:
        log_path = os.path.join(tmpdir, "telemetry.jsonl")
        with patch.dict(os.environ, {"AI_INTENT_TELEMETRY_PATH": log_path}, clear=False), \
                patch("orchestrator.intent_router._get_llm_router", return_value=router):
            result = interpret_prompt("یک بک تست برای ethusdt 1h انجام بده")

        assert result.intent == "Backtest"
        assert result.entities["symbol"] == "ETHUSDT"
        assert result.confidence <= 0.6
        assert result.clarifications == []

        entries = _read_entries(log_path)
        assert any(entry["source"] == "heuristic" for entry in entries)


def test_interpret_prompt_handles_llm_error():
    router = DummyLLM(None)
    router.classify = MagicMock(side_effect=RuntimeError("boom"))

    with tempfile.TemporaryDirectory() as tmpdir:
        log_path = os.path.join(tmpdir, "telemetry.jsonl")
        with patch("orchestrator.intent_router._get_llm_router", return_value=router), \
                patch.dict(os.environ, {"AI_INTENT_TELEMETRY_PATH": log_path}, clear=False):
            result = interpret_prompt("سیگنال بده")

        assert result.intent == "Signal"
        assert "symbol" not in result.entities
        assert result.clarifications

        entries = _read_entries(log_path)
        assert any(entry["source"] == "llm_error" for entry in entries)
