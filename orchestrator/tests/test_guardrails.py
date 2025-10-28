from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, Optional

import pytest

from orchestrator.guardrails import GuardrailViolation, signal_disclaimer_text
from orchestrator.intent_router import IntentResult
from orchestrator.conversation.models import GuardrailPlanStatus
from orchestrator.service import orchestrate_prompt
from orchestrator.ml_filter import build_ml_filter_summary, reset_ml_filter_cache
from ml.insights import reset_insight_singletons


class _ScoreStub:
    def __init__(self, score: float = 50.0, level: str = "CAUTION") -> None:
        self.score = score
        self.level = level

    def as_dict(self) -> Dict[str, Any]:
        return {"score": self.score, "level": self.level}


class _BehaviourStoreStub:
    def __init__(self) -> None:
        self.guardrail_calls: list[tuple[str, Dict[str, Any]]] = []
        self._cooldown: Optional[Dict[str, Any]] = None
        self._pending_follow_up: Optional[Dict[str, Any]] = None
        self._guardrail_state: Dict[str, Dict[str, Any]] = {}

    def upsert_guardrail_state(self, conversation_id: str, **kwargs: Any) -> Dict[str, Any]:
        state = {**self._guardrail_state.get(conversation_id, {}), **kwargs}
        self._guardrail_state[conversation_id] = state
        self.guardrail_calls.append((conversation_id, state))
        return state

    def fetch_guardrail_state(self, conversation_id: str) -> Optional[Dict[str, Any]]:
        return self._guardrail_state.get(conversation_id)

    def fetch_profile(self, user_id: str) -> Optional[Dict[str, Any]]:  # pragma: no cover - deterministic stub
        return None

    def get_active_cooldown(self, user_id: str) -> Optional[Dict[str, Any]]:
        return self._cooldown

    def get_coach_settings(self, user_id: str) -> Optional[Dict[str, Any]]:
        return None

    def get_next_pending_follow_up(self, user_id: str) -> Optional[Dict[str, Any]]:
        return self._pending_follow_up

    def fetch_behaviour_insights(self, user_id: str, lookback_days: int = 30) -> Dict[str, Any]:
        return {}

    def fetch_financial_psychology_score(self, user_id: str, lookback_days: int = 30) -> Optional[Dict[str, Any]]:
        return None

    def record_conversation_memory(
        self,
        *,
        user_id: str,
        prompt: str,
        intent_name: Optional[str],
        sentiment_score: float,
        sentiment_label: str,
        psychology_level: str,
        accepted_recommendation: bool,
    ) -> None:
        return None

    def fetch_conversation_memory(self, user_id: str, limit: int = 10) -> Dict[str, Any]:
        return {"overview": {}}

    def clear_cooldown(self, user_id: str) -> None:
        self._cooldown = None

    def upsert_coach_settings(self, **kwargs: Any) -> None:
        return None

    def upsert_cooldown(self, *, user_id: str, minutes: int, reason: str) -> None:
        self._cooldown = {
            "user_id": user_id,
            "minutes": minutes,
            "reason": reason,
            "expires_at": "2099-01-01T00:00:00+00:00",
        }

    def record_psychology_snapshot(
        self,
        *,
        user_id: str,
        sentiment_score: float,
        sentiment_label: str,
        psychology_score: int,
        psychology_level: str,
        bias_flags: list[Dict[str, Any]],
        recommendations: list[Dict[str, Any]],
    ) -> None:
        return None

    def update_from_envelope(self, envelope: Dict[str, Any]) -> None:
        return None

    def fetch_psychology_summary(self, user_id: str) -> Dict[str, Any]:
        return {}

    def cancel_pending_follow_ups(self, user_id: str) -> None:
        self._pending_follow_up = None

    def enqueue_follow_up(
        self,
        *,
        user_id: str,
        scheduled_at: str,
        template: str,
        context: Optional[Dict[str, Any]] = None,
        created_at: Optional[str] = None,
    ) -> Dict[str, Any]:
        self._pending_follow_up = {
            "user_id": user_id,
            "scheduled_at": scheduled_at,
            "template": template,
            "context": context or {},
            "created_at": created_at or "2099-01-01T00:00:00+00:00",
        }
        return self._pending_follow_up


@pytest.fixture(autouse=True)
def _configure_ml_filter_environment(monkeypatch, tmp_path):
    root = Path(__file__).resolve().parents[2]
    data_dir = root / "ml" / "tests" / "data"
    monkeypatch.setenv("AI_FEATURE_ANALYSIS_PATH", str(data_dir / "sample_feature_analysis.json"))
    monkeypatch.setenv("AI_TRAINING_REPORT_PATH", str(data_dir / "sample_training_report.json"))
    sample_model = {
        "learner": {
            "attributes": {"base_score": "0.5"},
            "gradient_booster": {
                "model": {
                    "trees": [
                        {
                            "tree_structure": {
                                "nodeid": 0,
                                "split": "f0",
                                "split_condition": 0.42,
                                "yes": 1,
                                "no": 2,
                                "missing": 1,
                                "children": [
                                    {"nodeid": 1, "leaf": 0.25},
                                    {"nodeid": 2, "leaf": -0.18},
                                ],
                            }
                        }
                    ]
                }
            },
        }
    }
    model_path = tmp_path / "sample_model.json"
    model_path.write_text(json.dumps(sample_model), encoding="utf-8")
    monkeypatch.setenv("AI_ML_MODEL_PATH", str(model_path))
    monkeypatch.setenv("AI_ML_FILTER_THRESHOLD", "0.6")
    monkeypatch.setenv("AI_ML_FILTER_THRESHOLD_TOLERANCE", "0.05")
    reset_ml_filter_cache()
    reset_insight_singletons()
    yield
    reset_ml_filter_cache()
    reset_insight_singletons()


def _valid_ml_filter_payload() -> Dict[str, Any]:
    summary = build_ml_filter_summary()
    model = summary.get("model", {}) if isinstance(summary, dict) else {}
    return {
        "enabled": True,
        "model_path": model.get("path") or model.get("resolved_path"),
        "threshold": summary.get("threshold", 0.6),
    }


def _stub_orchestrator(
    monkeypatch,
    intent: IntentResult,
    plan: Any,
    execute_plan_stub=None,
    behaviour_store_stub=None,
) -> None:
    if behaviour_store_stub is None:
        monkeypatch.setattr("orchestrator.service.BehaviourStore.from_env", lambda: None)
    else:
        monkeypatch.setattr("orchestrator.service.BehaviourStore.from_env", lambda: behaviour_store_stub)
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
        jobs=[{"payload": {"symbol": "ETHUSDT", "dataset": {"lookback": "10d"}, "ml_filter": _valid_ml_filter_payload()}}],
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
        jobs=[{"payload": {"symbol": "SOLUSDT", "dataset": {"lookback": "60d"}, "ml_filter": _valid_ml_filter_payload()}}],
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
        jobs=[{"type": "Signal", "payload": {"symbol": "SOLUSDT", "dataset": {"lookback": "10d"}, "ml_filter": _valid_ml_filter_payload()}}],
        post_processors=[],
    )

    def _execute_plan(_plan, dry_run=False):
        raise AssertionError("execute_plan should not run when disclaimer not acknowledged")

    _stub_orchestrator(monkeypatch, intent, plan, execute_plan_stub=_execute_plan)

    with pytest.raises(GuardrailViolation) as excinfo:
        orchestrate_prompt("signal", user_id="user-3", execute=True)

    assert excinfo.value.code == "SignalDisclaimerRequired"
    assert excinfo.value.details["disclaimer"] == signal_disclaimer_text()


def test_signal_disclaimer_respects_persisted_ack(monkeypatch):
    monkeypatch.setenv("AI_ALLOWED_SYMBOLS", "SOLUSDT")
    intent = IntentResult(
        intent="Signal",
        confidence=0.9,
        entities={"symbol": "SOLUSDT", "lookback": "10d"},
        clarifications=[],
        prompt="signal",
    )
    plan = SimpleNamespace(
        plan_id="plan-ack",
        jobs=[{"type": "Signal", "payload": {"symbol": "SOLUSDT", "dataset": {"lookback": "10d"}, "ml_filter": _valid_ml_filter_payload()}}],
        post_processors=[],
    )
    store_stub = _BehaviourStoreStub()
    store_stub._guardrail_state["conv-ack"] = {
        "acknowledged": True,
        "cooldown_active": False,
        "plan_status": GuardrailPlanStatus.IDLE.value,
        "updated_at": "2099-01-01T00:00:00+00:00",
    }

    _stub_orchestrator(monkeypatch, intent, plan, behaviour_store_stub=store_stub)

    envelope = orchestrate_prompt(
        "signal",
        user_id="user-ack",
        conversation_id="conv-ack",
        execute=True,
    )

    compliance = envelope["metadata"].get("compliance", {})
    assert compliance["acknowledged"] is True

    persisted_state = store_stub.fetch_guardrail_state("conv-ack")
    assert persisted_state is not None
    assert persisted_state.get("acknowledged") is True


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
        jobs=[{"type": "Signal", "payload": {"symbol": "SOLUSDT", "dataset": {"lookback": "10d"}, "ml_filter": _valid_ml_filter_payload()}}],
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


def test_orchestrate_prompt_persists_guardrail_state(monkeypatch):
    monkeypatch.setenv("AI_ALLOWED_SYMBOLS", "SOLUSDT")
    intent = IntentResult(
        intent="Signal",
        confidence=0.9,
        entities={"symbol": "SOLUSDT", "lookback": "10d"},
        clarifications=[],
        prompt="persist",
    )
    plan = SimpleNamespace(
        plan_id="plan-guardrail",
        jobs=[{"type": "Signal", "payload": {"symbol": "SOLUSDT", "dataset": {"lookback": "10d"}, "ml_filter": _valid_ml_filter_payload()}}],
        post_processors=[],
    )
    store_stub = _BehaviourStoreStub()

    _stub_orchestrator(monkeypatch, intent, plan, behaviour_store_stub=store_stub)

    orchestrate_prompt(
        "persist",
        user_id="user-guardrail",
        conversation_id="conv-42",
        execute=True,
        signal_disclaimer_acknowledged=True,
    )

    assert store_stub.guardrail_calls, "guardrail state should be persisted"
    conversation_id, payload = store_stub.guardrail_calls[-1]
    assert conversation_id == "conv-42"
    assert payload["plan_status"] == GuardrailPlanStatus.SUCCESS.value
    assert payload["acknowledged"] is True
    assert payload["cooldown_active"] is False


def test_orchestrate_prompt_marks_cooldown_when_blocked(monkeypatch):
    monkeypatch.setenv("AI_ALLOWED_SYMBOLS", "SOLUSDT")
    intent = IntentResult(
        intent="Signal",
        confidence=0.9,
        entities={"symbol": "SOLUSDT", "lookback": "10d"},
        clarifications=[],
        prompt="cooldown",
    )
    plan = SimpleNamespace(
        plan_id="plan-cooldown",
        jobs=[{"type": "Signal", "payload": {"symbol": "SOLUSDT", "dataset": {"lookback": "10d"}, "ml_filter": _valid_ml_filter_payload()}}],
        post_processors=[],
    )
    store_stub = _BehaviourStoreStub()
    store_stub._cooldown = {"reason": "Psychology cooldown", "expires_at": "2099-01-01T00:00:00+00:00"}

    def _failing_execute(_plan, dry_run=False):
        raise AssertionError("execute_plan should not be invoked when cooldown blocks execution")

    _stub_orchestrator(
        monkeypatch,
        intent,
        plan,
        execute_plan_stub=_failing_execute,
        behaviour_store_stub=store_stub,
    )

    orchestrate_prompt(
        "cooldown",
        user_id="user-cooldown",
        conversation_id="conv-cd",
        execute=True,
        signal_disclaimer_acknowledged=True,
    )

    assert store_stub.guardrail_calls, "guardrail state should capture cooldown"
    _, payload = store_stub.guardrail_calls[-1]
    assert payload["plan_status"] == GuardrailPlanStatus.COOLDOWN.value
    assert payload["cooldown_active"] is True


def test_ml_filter_disabled_blocks_execution(monkeypatch):
    monkeypatch.setenv("AI_ALLOWED_SYMBOLS", "SOLUSDT")
    intent = IntentResult(
        intent="Backtest",
        confidence=0.9,
        entities={"symbol": "SOLUSDT", "lookback": "10d"},
        clarifications=[],
        prompt="ml-disabled",
    )
    ml_payload = _valid_ml_filter_payload()
    ml_payload["enabled"] = False
    plan = SimpleNamespace(
        plan_id="plan-ml-disabled",
        jobs=[{"payload": {"symbol": "SOLUSDT", "dataset": {"lookback": "10d"}, "ml_filter": ml_payload}}],
        post_processors=[],
    )
    _stub_orchestrator(monkeypatch, intent, plan)

    with pytest.raises(GuardrailViolation) as excinfo:
        orchestrate_prompt("ml-disabled", user_id="user-ml")

    assert excinfo.value.code == "MlFilterDisabled"


def test_ml_filter_threshold_too_low(monkeypatch):
    monkeypatch.setenv("AI_ALLOWED_SYMBOLS", "SOLUSDT")
    summary = build_ml_filter_summary()
    recommended = summary.get("recommended_threshold") or summary.get("threshold")
    tolerance = summary.get("threshold_tolerance", 0.05)
    low_threshold = max(0.01, (recommended or 0.6) - tolerance - 0.05)

    intent = IntentResult(
        intent="Backtest",
        confidence=0.9,
        entities={"symbol": "SOLUSDT", "lookback": "10d"},
        clarifications=[],
        prompt="ml-low-threshold",
    )
    ml_payload = _valid_ml_filter_payload()
    ml_payload["threshold"] = low_threshold
    plan = SimpleNamespace(
        plan_id="plan-ml-threshold",
        jobs=[{"payload": {"symbol": "SOLUSDT", "dataset": {"lookback": "10d"}, "ml_filter": ml_payload}}],
        post_processors=[],
    )
    _stub_orchestrator(monkeypatch, intent, plan)

    with pytest.raises(GuardrailViolation) as excinfo:
        orchestrate_prompt("ml-low-threshold", user_id="user-ml-threshold")

    assert excinfo.value.code == "MlFilterThresholdTooLow"


def test_ml_filter_missing_configuration(monkeypatch):
    monkeypatch.setenv("AI_ALLOWED_SYMBOLS", "SOLUSDT")
    intent = IntentResult(
        intent="Backtest",
        confidence=0.9,
        entities={"symbol": "SOLUSDT", "lookback": "10d"},
        clarifications=[],
        prompt="ml-missing",
    )
    plan = SimpleNamespace(
        plan_id="plan-ml-missing",
        jobs=[{"payload": {"symbol": "SOLUSDT", "dataset": {"lookback": "10d"}}}],
        post_processors=[],
    )
    _stub_orchestrator(monkeypatch, intent, plan)

    with pytest.raises(GuardrailViolation) as excinfo:
        orchestrate_prompt("ml-missing", user_id="user-ml-missing")

    assert excinfo.value.code == "MlFilterMissing"


def test_ml_filter_model_unavailable(monkeypatch):
    monkeypatch.setenv("AI_ALLOWED_SYMBOLS", "SOLUSDT")
    missing_path = Path("/tmp/nonexistent_model.json")
    monkeypatch.setenv("AI_ML_MODEL_PATH", str(missing_path))
    reset_ml_filter_cache()
    intent = IntentResult(
        intent="Backtest",
        confidence=0.9,
        entities={"symbol": "SOLUSDT", "lookback": "10d"},
        clarifications=[],
        prompt="ml-model-missing",
    )
    ml_payload = {
        "enabled": True,
        "model_path": str(missing_path),
        "threshold": 0.6,
    }
    plan = SimpleNamespace(
        plan_id="plan-ml-model-missing",
        jobs=[{"payload": {"symbol": "SOLUSDT", "dataset": {"lookback": "10d"}, "ml_filter": ml_payload}}],
        post_processors=[],
    )
    _stub_orchestrator(monkeypatch, intent, plan)

    with pytest.raises(GuardrailViolation) as excinfo:
        orchestrate_prompt("ml-model-missing", user_id="user-ml-model")

    assert excinfo.value.code == "MlFilterUnavailable"
