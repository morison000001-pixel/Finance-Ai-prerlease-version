from __future__ import annotations

from types import SimpleNamespace
from typing import Any, Dict

import pytest

from orchestrator.guardrails import GuardrailViolation, signal_disclaimer_text
from orchestrator.intent_router import IntentResult
from orchestrator.service import orchestrate_prompt


class _ScoreStub:
    def __init__(self, score: float = 50.0, level: str = "CAUTION") -> None:
        self.score = score
        self.level = level

    def as_dict(self) -> Dict[str, Any]:
        return {"score": self.score, "level": self.level}


def _stub_orchestrator(monkeypatch, intent: IntentResult, plan: Any, execute_plan_stub=None) -> None:
    monkeypatch.setattr("orchestrator.service.BehaviourStore.from_env", lambda: None)
    monkeypatch.setattr("orchestrator.service.interpret_prompt", lambda prompt: intent)
    monkeypatch.setattr("orchestrator.service.build_plan", lambda intent_result, user_id=None: plan)
    monkeypatch.setattr("orchestrator.service.attach_market_pulse", lambda envelope: envelope)
    monkeypatch.setattr("orchestrator.service.write_audit_entry", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        "orchestrator.service.classify_sentiment",
        lambda prompt: SimpleNamespace(score=0.0, label="NEUTRAL"),
    )
    monkeypatch.setattr(
        "orchestrator.service.detect_biases",
        lambda *args, **kwargs: [],
    )
    monkeypatch.setattr(
        "orchestrator.service.compute_psychology_score",
        lambda sentiment_score, behaviour_profile, bias_flags: _ScoreStub(),
    )
    monkeypatch.setattr(
        "orchestrator.service.generate_recommendations",
        lambda score, bias_flags, behaviour_profile: [],
    )
    if execute_plan_stub is not None:
        monkeypatch.setattr("orchestrator.service.execute_plan", execute_plan_stub)
    else:
        monkeypatch.setattr(
            "orchestrator.service.execute_plan",
            lambda plan, dry_run=False: {
                "status": "SUCCEEDED",
                "jobs": [],
                "post_processors": plan.post_processors,
                "data_fetch": [],
            },
        )


def test_symbol_allowlist_blocks_disallowed_symbol(monkeypatch):
    monkeypatch.setenv("AI_ALLOWED_SYMBOLS", "BTCUSDT,SOLUSDT")
    intent = IntentResult(
        intent="Backtest",
        confidence=0.9,
        entities={"symbol": "ETHUSDT", "lookback": "10d"},
        clarifications=[],
        prompt="block",
    )
    plan = SimpleNamespace(
        plan_id="plan-1",
        jobs=[{"payload": {"symbol": "ETHUSDT", "dataset": {"lookback": "10d"}}}],
        post_processors=[],
    )
    _stub_orchestrator(monkeypatch, intent, plan)

    with pytest.raises(GuardrailViolation) as excinfo:
        orchestrate_prompt("block", user_id="user-1")

    assert excinfo.value.code == "SymbolNotAllowed"
    assert excinfo.value.details["symbol"] == "ETHUSDT"


def test_lookback_limit_enforced(monkeypatch):
    monkeypatch.setenv("AI_MAX_LOOKBACK_DAYS", "30")
    intent = IntentResult(
        intent="Backtest",
        confidence=0.9,
        entities={"symbol": "SOLUSDT", "lookback": "60d"},
        clarifications=[],
        prompt="lookback",
    )
    plan = SimpleNamespace(
        plan_id="plan-2",
        jobs=[{"payload": {"symbol": "SOLUSDT", "dataset": {"lookback": "60d"}}}],
        post_processors=[],
    )
    _stub_orchestrator(monkeypatch, intent, plan)

    with pytest.raises(GuardrailViolation) as excinfo:
        orchestrate_prompt("lookback", user_id="user-2")

    assert excinfo.value.code == "LookbackTooLarge"
    assert excinfo.value.details["limit_days"] == 30


def test_signal_disclaimer_requires_ack_before_execution(monkeypatch):
    monkeypatch.setenv("AI_ALLOWED_SYMBOLS", "SOLUSDT")
    intent = IntentResult(
        intent="Signal",
        confidence=0.9,
        entities={"symbol": "SOLUSDT", "lookback": "10d"},
        clarifications=[],
        prompt="signal",
    )
    plan = SimpleNamespace(
        plan_id="plan-3",
        jobs=[{"type": "Signal", "payload": {"symbol": "SOLUSDT", "dataset": {"lookback": "10d"}}}],
        post_processors=[],
    )

    def _execute_plan(_plan, dry_run=False):
        raise AssertionError("execute_plan should not run when disclaimer not acknowledged")

    _stub_orchestrator(monkeypatch, intent, plan, execute_plan_stub=_execute_plan)

    with pytest.raises(GuardrailViolation) as excinfo:
        orchestrate_prompt("signal", user_id="user-3", execute=True)

    assert excinfo.value.code == "SignalDisclaimerRequired"
    assert excinfo.value.details["disclaimer"] == signal_disclaimer_text()


def test_signal_disclaimer_metadata_included(monkeypatch):
    monkeypatch.setenv("AI_ALLOWED_SYMBOLS", "SOLUSDT")
    intent = IntentResult(
        intent="Signal",
        confidence=0.9,
        entities={"symbol": "SOLUSDT", "lookback": "10d"},
        clarifications=[],
        prompt="preview",
    )
    plan = SimpleNamespace(
        plan_id="plan-4",
        jobs=[{"type": "Signal", "payload": {"symbol": "SOLUSDT", "dataset": {"lookback": "10d"}}}],
        post_processors=[],
    )
    _stub_orchestrator(monkeypatch, intent, plan)

    envelope = orchestrate_prompt("preview", user_id="user-4")
    compliance = envelope["metadata"].get("compliance", {})

    assert compliance["ack_required"] is True
    assert compliance["acknowledged"] is False
    assert compliance["signal_disclaimer"] == signal_disclaimer_text()

    acknowledged = orchestrate_prompt(
        "preview",
        user_id="user-4",
        signal_disclaimer_acknowledged=True,
    )
    compliance_ack = acknowledged["metadata"].get("compliance", {})
    assert compliance_ack["acknowledged"] is True
