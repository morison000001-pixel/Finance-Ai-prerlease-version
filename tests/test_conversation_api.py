import json
import os
import shutil
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient  # type: ignore

from orchestrator.behaviour import BehaviourStore
from orchestrator.conversation.api import app
from orchestrator.market_pulse import MarketPulseSnapshot


def test_psychology_history_endpoint_returns_recent_snapshots() -> None:
    temp_dir = Path(tempfile.mkdtemp())
    store = BehaviourStore(temp_dir / "behaviour.sqlite")
    try:
        store.record_psychology_snapshot(
            user_id="user-1",
            sentiment_score=-0.4,
            sentiment_label="NEGATIVE",
            psychology_score=42,
            psychology_level="CAUTION",
            bias_flags=[{"bias": "EMOTIONAL_DISTRESS", "severity": "HIGH", "rationale": ""}],
            recommendations=[{"type": "COOLDOWN", "title": "Pause", "message": ""}],
            logged_at="2025-10-12T09:55:00+00:00",
        )
        store.record_psychology_snapshot(
            user_id="user-1",
            sentiment_score=0.3,
            sentiment_label="POSITIVE",
            psychology_score=76,
            psychology_level="STABLE",
            bias_flags=[],
            recommendations=[],
            logged_at="2025-10-12T10:00:00+00:00",
        )

        with patch("orchestrator.conversation.api.BehaviourStore.from_env", return_value=store):
            with TestClient(app) as client:
                response = client.get("/v1/users/user-1/psychology", params={"limit": 2})
    finally:
        store.close()
        shutil.rmtree(temp_dir, ignore_errors=True)

    assert response.status_code == 200
    payload = response.json()
    assert payload["user_id"] == "user-1"
    assert len(payload["history"]) == 2
    assert payload["history"][0]["psychology"]["score"] == 76


def test_psychology_history_endpoint_handles_missing_store() -> None:
    with patch("orchestrator.conversation.api.BehaviourStore.from_env", return_value=None):
        client = TestClient(app)
        response = client.get("/v1/users/a-user/psychology")

    assert response.status_code == 503
    assert response.json()["detail"] == "Behaviour store not configured"


def test_psychology_summary_endpoint_returns_aggregates() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        store = BehaviourStore(Path(tmpdir) / "behaviour.sqlite")
        store.record_psychology_snapshot(
            user_id="user-1",
            sentiment_score=-0.5,
            sentiment_label="NEGATIVE",
            psychology_score=45,
            psychology_level="CAUTION",
            bias_flags=[{"bias": "LOSS_AVERSION", "severity": "MEDIUM", "rationale": ""}],
            recommendations=[{"type": "COOLDOWN", "title": "Pause", "message": ""}],
        )
        with patch("orchestrator.conversation.api.BehaviourStore.from_env", return_value=store):
            with TestClient(app) as client:
                response = client.get("/v1/users/user-1/psychology/summary", params={"lookback_days": 7})
        store.close()

    assert response.status_code == 200
    payload = response.json()
    assert payload["samples"] == 1
    assert payload["bias_frequencies"]["LOSS_AVERSION"] == 1
    assert payload["latest_score"] == 45
    assert payload["trend"] == "STABLE"


def test_psychology_summary_endpoint_handles_missing_store() -> None:
    with patch("orchestrator.conversation.api.BehaviourStore.from_env", return_value=None):
        client = TestClient(app)
        response = client.get("/v1/users/user-xyz/psychology/summary")

    assert response.status_code == 503
    assert response.json()["detail"] == "Behaviour store not configured"


def test_psychology_cooldown_endpoint_returns_active_cooldown() -> None:
    temp_dir = Path(tempfile.mkdtemp())
    store = BehaviourStore(temp_dir / "behaviour.sqlite")
    try:
        store.upsert_cooldown(user_id="user-1", minutes=15, reason="Cooldown recommendation")

        with patch("orchestrator.conversation.api.BehaviourStore.from_env", return_value=store):
            with TestClient(app) as client:
                response = client.get("/v1/users/user-1/psychology/cooldown")
    finally:
        store.close()
        shutil.rmtree(temp_dir, ignore_errors=True)

    assert response.status_code == 200
    payload = response.json()
    assert payload["user_id"] == "user-1"
    assert payload["reason"] == "Cooldown recommendation"
    assert "T" in payload["expires_at"]


def test_psychology_cooldown_endpoint_handles_missing_store() -> None:
    with patch("orchestrator.conversation.api.BehaviourStore.from_env", return_value=None):
        with TestClient(app) as client:
            response = client.get("/v1/users/user-77/psychology/cooldown")

    assert response.status_code == 503
    assert response.json()["detail"] == "Behaviour store not configured"


def test_psychology_cooldown_endpoint_returns_404_when_inactive() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        store = BehaviourStore(Path(tmpdir) / "behaviour.sqlite")
        with patch("orchestrator.conversation.api.BehaviourStore.from_env", return_value=store):
            with TestClient(app) as client:
                response = client.get("/v1/users/user-404/psychology/cooldown")
        store.close()

    assert response.status_code == 404
    assert response.json()["detail"] == "No active psychology cooldown"


def test_market_pulse_endpoint_returns_snapshot() -> None:
    snapshot = MarketPulseSnapshot(
        timestamp=datetime(2025, 10, 12, 14, 30, tzinfo=UTC),
        pulse=64,
        components={"user_flow": 0.72, "sentiment": 0.48, "onchain": 0.6},
    )
    with patch("orchestrator.conversation.api.compute_market_pulse", return_value=snapshot):
        with TestClient(app) as client:
            response = client.get("/v1/market/pulse", params={"allow_cache": False})

    assert response.status_code == 200
    payload = response.json()
    assert payload["pulse"] == 64
    assert payload["components"]["user_flow"] == 0.72
    assert payload["timestamp"].startswith("2025-10-12T14:30:00")
    assert "weights" in payload
    assert "sources" in payload
    assert "freshness_seconds" in payload


def test_behaviour_insights_endpoint_returns_data() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        store = BehaviourStore(Path(tmpdir) / "behaviour.sqlite")
        envelope = {
            "metadata": {"user_id": "user-6", "prompt": "run plan"},
            "plan": {"plan_id": "plan-1"},
            "execution": {"status": "COMPLETED"},
        }
        store.update_from_envelope(envelope)
        store.record_psychology_snapshot(
            user_id="user-6",
            sentiment_score=-0.3,
            sentiment_label="NEGATIVE",
            psychology_score=50,
            psychology_level="CAUTION",
            bias_flags=[{"bias": "REVENGE_TRADING", "severity": "HIGH", "rationale": "loss"}],
            recommendations=[],
            logged_at="2025-10-12T09:00:00+00:00",
        )
        store.record_psychology_snapshot(
            user_id="user-6",
            sentiment_score=0.2,
            sentiment_label="POSITIVE",
            psychology_score=60,
            psychology_level="STABLE",
            bias_flags=[{"bias": "REVENGE_TRADING", "severity": "MEDIUM", "rationale": "coaching"}],
            recommendations=[],
            logged_at="2025-10-12T12:00:00+00:00",
        )

        with patch("orchestrator.conversation.api.BehaviourStore.from_env", return_value=store):
            with TestClient(app) as client:
                response = client.get("/v1/users/user-6/behaviour/insights", params={"lookback_days": 30})
        store.close()

    assert response.status_code == 200
    payload = response.json()
    assert payload["user_id"] == "user-6"
    assert payload["metrics"]["prompts_total"] == 1
    assert payload["mistakes"]["bias_counts"]["REVENGE_TRADING"] == 2
    heatmap = payload["mistakes"]["bias_heatmap"]["REVENGE_TRADING"]
    assert heatmap["HIGH"] == 1
    assert heatmap["MEDIUM"] == 1
    assert payload["trends"]["score_direction"] == "UP"


def test_psychology_scorecard_endpoint_returns_summary() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        store = BehaviourStore(Path(tmpdir) / "behaviour.sqlite")
        store.record_psychology_snapshot(
            user_id="user-score",
            sentiment_score=-0.1,
            sentiment_label="NEGATIVE",
            psychology_score=52,
            psychology_level="CAUTION",
            bias_flags=[{"bias": "REVENGE_TRADING", "severity": "MEDIUM", "rationale": "loss"}],
            recommendations=[],
            logged_at="2025-10-12T09:00:00+00:00",
        )
        store.record_psychology_snapshot(
            user_id="user-score",
            sentiment_score=0.2,
            sentiment_label="POSITIVE",
            psychology_score=66,
            psychology_level="STABLE",
            bias_flags=[{"bias": "REVENGE_TRADING", "severity": "LOW", "rationale": "recovery"}],
            recommendations=[],
            logged_at="2025-10-12T12:00:00+00:00",
        )

        with patch("orchestrator.conversation.api.BehaviourStore.from_env", return_value=store):
            with TestClient(app) as client:
                response = client.get("/v1/users/user-score/psychology/scorecard")
        store.close()

    assert response.status_code == 200
    payload = response.json()
    assert payload["user_id"] == "user-score"
    assert "discipline" in payload["dimensions"]
    assert payload["bias_events"]


def test_strategy_preview_endpoint_returns_meta(monkeypatch) -> None:
    class _Combo:
        def as_dict(self) -> dict:
            return {"features": ["rsi"], "score": 0.82, "metrics": {}, "rationale": "test"}

    class _FakeRecommender:
        def recommend(self, **_: object):
            return [_Combo()]

    class _FakeMetaEvaluator:
        def evaluate(self, blueprint: object, combinations: object):
            return {"score": 0.61, "plan_feature_count": len(getattr(blueprint, "indicators", [])), "combinations": len(combinations)}

    class _FakeExplainability:
        def plan_explanations(self, blueprint: object, combinations: object):
            return {"top_features": ["rsi"], "combination_count": len(combinations), "plan_feature_count": len(getattr(blueprint, "indicators", []))}

    monkeypatch.setattr(
        "orchestrator.conversation.api.get_indicator_combination_recommender",
        lambda: _FakeRecommender(),
    )
    monkeypatch.setattr(
        "orchestrator.conversation.api.get_meta_evaluator",
        lambda: _FakeMetaEvaluator(),
    )
    monkeypatch.setattr(
        "orchestrator.conversation.api.get_explainability_engine",
        lambda: _FakeExplainability(),
    )

    with TestClient(app) as client:
        response = client.post(
            "/v1/strategy/preview",
            json={
                "description": "Use RSI for entries",
                "symbol": "SOLUSDT",
                "timeframe": "1h",
                "top_n": 3,
            },
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["blueprint"]["name"]
    assert payload["meta_evaluation"]["score"] == 0.61
    assert payload["indicator_combinations"]


def test_behaviour_profile_endpoint_returns_profile() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        store = BehaviourStore(Path(tmpdir) / "behaviour.sqlite")
        envelope = {
            "metadata": {"user_id": "user-7", "prompt": "run plan"},
            "plan": {"plan_id": "plan-xyz"},
            "execution": {"status": "COMPLETED"},
        }
        store.update_from_envelope(envelope)

        with patch("orchestrator.conversation.api.BehaviourStore.from_env", return_value=store):
            with TestClient(app) as client:
                response = client.get("/v1/users/user-7/behaviour/profile")
        store.close()

    assert response.status_code == 200
    payload = response.json()
    assert payload["user_id"] == "user-7"
    assert payload["prompts_total"] == 1
    assert payload["last_plan_id"] == "plan-xyz"


def test_behaviour_profile_endpoint_returns_404_for_missing_profile() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        store = BehaviourStore(Path(tmpdir) / "behaviour.sqlite")
        with patch("orchestrator.conversation.api.BehaviourStore.from_env", return_value=store):
            with TestClient(app) as client:
                response = client.get("/v1/users/ghost/behaviour/profile")
        store.close()

    assert response.status_code == 404
    assert response.json()["detail"] == "Behaviour profile not found"


def test_behaviour_profile_endpoint_handles_missing_store() -> None:
    with patch("orchestrator.conversation.api.BehaviourStore.from_env", return_value=None):
        with TestClient(app) as client:
            response = client.get("/v1/users/ghost/behaviour/profile")

    assert response.status_code == 503
    assert response.json()["detail"] == "Behaviour store not configured"


def test_coach_settings_endpoint_returns_default_when_absent() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        store = BehaviourStore(Path(tmpdir) / "behaviour.sqlite")
        with patch("orchestrator.conversation.api.BehaviourStore.from_env", return_value=store):
            with TestClient(app) as client:
                response = client.get("/v1/users/user-42/coach/settings")
        store.close()

    assert response.status_code == 200
    payload = response.json()
    assert payload["user_id"] == "user-42"
    assert payload["persona"]["name"] == "calm_coach"
    assert payload["follow_up_enabled"] is False
    assert payload["follow_up_schedule"] is None


def test_coach_settings_update_endpoint_persists_preferences() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        store = BehaviourStore(Path(tmpdir) / "behaviour.sqlite")
        with patch("orchestrator.conversation.api.BehaviourStore.from_env", return_value=store):
            with TestClient(app) as client:
                response = client.put(
                    "/v1/users/user-43/coach/settings",
                    json={
                        "persona": "strict_mentor",
                        "tone": "direct",
                        "traits": ["disciplined", "focused"],
                        "follow_up": {
                            "enabled": True,
                            "frequency": "weekly",
                            "local_time": "07:45",
                            "topics": ["risk_review"],
                        },
                    },
                )

                get_response = client.get("/v1/users/user-43/coach/settings")
        store.close()

    assert response.status_code == 200
    payload = response.json()
    assert payload["persona"]["name"] == "strict_mentor"
    assert payload["persona"]["tone"] == "direct"
    assert payload["follow_up_enabled"] is True
    assert payload["follow_up_schedule"]["frequency"] == "weekly"
    assert payload["follow_up_schedule"]["local_time"] == "07:45"
    assert payload["follow_up_schedule"]["topics"] == ["risk_review"]

    assert get_response.status_code == 200
    persisted = get_response.json()
    assert persisted["follow_up_enabled"] is True
    assert persisted["follow_up_schedule"]["topics"] == ["risk_review"]


def test_coach_follow_ups_due_endpoint_returns_items() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        store = BehaviourStore(Path(tmpdir) / "behaviour.sqlite")
        store.enqueue_follow_up(
            user_id="follow-user",
            scheduled_at=(datetime.now(tz=UTC) - timedelta(minutes=5)).isoformat(),
            template="coach_daily_check_in",
            context={"persona": {"name": "calm_coach"}},
        )
        with patch("orchestrator.conversation.api.BehaviourStore.from_env", return_value=store):
            with TestClient(app) as client:
                response = client.get("/v1/coach/follow-ups/due", params={"limit": 10})
        store.close()

    assert response.status_code == 200
    payload = response.json()
    assert payload["items"]
    first = payload["items"][0]
    assert first["user_id"] == "follow-user"
    assert first["status"] == "PENDING"


def test_coach_follow_up_deliver_endpoint_marks_sent() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        store = BehaviourStore(Path(tmpdir) / "behaviour.sqlite")
        record = store.enqueue_follow_up(
            user_id="follow-user",
            scheduled_at=datetime.now(tz=UTC).isoformat(),
            template="coach_follow_up",
        )
        with patch("orchestrator.conversation.api.BehaviourStore.from_env", return_value=store):
            with TestClient(app) as client:
                response = client.post(f"/v1/coach/follow-ups/{record['id']}/deliver", json={})
        store.close()

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "SENT"
    assert payload["delivered_at"] is not None


def test_conversation_memory_endpoint_returns_entries() -> None:
    temp_dir = Path(tempfile.mkdtemp())
    store = BehaviourStore(temp_dir / "behaviour.sqlite")
    try:
        store.record_conversation_memory(
            user_id="memory-user",
            prompt="سلام",
            intent_name="Signal",
            sentiment_score=0.35,
            sentiment_label="POSITIVE",
            psychology_level="STABLE",
            accepted_recommendation=True,
            logged_at="2025-10-12T10:00:00+00:00",
        )
        with patch("orchestrator.conversation.api.BehaviourStore.from_env", return_value=store):
            with TestClient(app) as client:
                response = client.get(
                    "/v1/users/memory-user/memory",
                    params={"limit": 5},
                )
    finally:
        store.close()
        shutil.rmtree(temp_dir, ignore_errors=True)

    assert response.status_code == 200
    payload = response.json()
    assert payload["overview"]["total_entries"] >= 1
    assert payload["overview"]["accepted_recommendations"] >= 1
    assert payload["items"][0]["mood_label"] == "BALANCED"


def test_conversation_memory_endpoint_handles_missing_store() -> None:
    with patch("orchestrator.conversation.api.BehaviourStore.from_env", return_value=None):
        with TestClient(app) as client:
            response = client.get("/v1/users/whoever/memory")

    assert response.status_code == 503
    assert response.json()["detail"] == "Behaviour store not configured"


def test_conversation_history_endpoint_returns_recent_entries() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        log_path = Path(tmpdir) / "audit.log.jsonl"
        entries = [
            {
                "metadata": {
                    "request_id": "req-1",
                    "logged_at": "2025-10-12T10:00:00+00:00",
                    "prompt": "first",
                    "user_id": "chat-user",
                },
                "intent": {"name": "Backtest", "confidence": 0.4, "entities": {"symbol": "SOLUSDT"}},
                "execution": {"status": "SKIPPED"},
            },
            {
                "metadata": {
                    "request_id": "req-2",
                    "logged_at": "2025-10-12T11:00:00+00:00",
                    "prompt": "second",
                    "user_id": "chat-user",
                    "sentiment": {"score": 0.2, "label": "POSITIVE"},
                },
                "intent": {
                    "name": "Signal",
                    "confidence": 0.75,
                    "entities": {"symbol": "BTCUSDT"},
                    "clarifications": [],
                },
                "execution": {"status": "COMPLETED"},
                "artifacts": {
                    "psychology": {"score_card": {"score": 72, "level": "STABLE"}},
                    "behaviour": {"insights": {"metrics": {"execution_rate": 0.8}}},
                },
            },
        ]
        log_path.write_text("\n".join(json.dumps(item) for item in entries) + "\n", encoding="utf-8")

        with patch.dict(os.environ, {"AI_AUDIT_LOG_PATH": str(log_path)}):
            with TestClient(app) as client:
                response = client.get(
                    "/v1/users/chat-user/conversation/history",
                    params={"limit": 2},
                )

    assert response.status_code == 200
    payload = response.json()
    assert payload["user_id"] == "chat-user"
    assert len(payload["items"]) == 2
    latest = payload["items"][0]
    assert latest["request_id"] == "req-2"
    assert latest["intent_name"] == "Signal"
    assert latest["psychology_score"] == 72


def test_conversation_history_endpoint_handles_missing_log(tmp_path: Path) -> None:
    missing_path = tmp_path / "no-log.jsonl"
    with patch.dict(os.environ, {"AI_AUDIT_LOG_PATH": str(missing_path)}):
        with TestClient(app) as client:
            response = client.get(
                "/v1/users/absent-user/conversation/history",
                params={"limit": 5},
            )

    assert response.status_code == 200
    payload = response.json()
    assert payload["items"] == []
