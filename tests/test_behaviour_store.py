import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

from orchestrator.behaviour import BehaviourStore


def test_record_and_fetch_psychology_snapshots_preserves_latest_first():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "behaviour.sqlite"
        store = BehaviourStore(db_path)
        try:
            store.record_psychology_snapshot(
                user_id="user-1",
                sentiment_score=-0.4,
                sentiment_label="NEGATIVE",
                psychology_score=42,
                psychology_level="CAUTION",
                bias_flags=[{"bias": "EMOTIONAL_DISTRESS", "severity": "HIGH", "rationale": ""}],
                recommendations=[{"type": "COOLDOWN", "title": "Pause", "message": ""}],
                logged_at="2025-01-01T10:00:00+00:00",
            )
            store.record_psychology_snapshot(
                user_id="user-1",
                sentiment_score=0.3,
                sentiment_label="POSITIVE",
                psychology_score=76,
                psychology_level="STABLE",
                bias_flags=[],
                recommendations=[],
                logged_at="2025-01-01T10:05:00+00:00",
            )

            snapshots = store.fetch_recent_psychology("user-1", limit=5)
        finally:
            store.close()

        assert len(snapshots) == 2
        assert snapshots[0]["psychology"]["score"] == 76
        assert snapshots[1]["psychology"]["score"] == 42


def test_fetch_recent_psychology_respects_limit():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "behaviour.sqlite"
        store = BehaviourStore(db_path)
        try:
            base_time = datetime(2025, 1, 1, 12, 0, tzinfo=UTC)
            for i in range(10):
                store.record_psychology_snapshot(
                    user_id="user-2",
                    sentiment_score=0.1 * i,
                    sentiment_label="POSITIVE",
                    psychology_score=50 + i,
                    psychology_level="STABLE",
                    bias_flags=[],
                    recommendations=[],
                    logged_at=(base_time + timedelta(minutes=i)).isoformat(),
                )

            snapshots = store.fetch_recent_psychology("user-2", limit=3)
        finally:
            store.close()
    assert len(snapshots) == 3
    assert [snap["psychology"]["score"] for snap in snapshots] == [59, 58, 57]


def test_cooldown_upsert_and_fetch():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "behaviour.sqlite"
        store = BehaviourStore(db_path)
        try:
            store.upsert_cooldown(user_id="user-3", minutes=15, reason="Pause")
            cooldown = store.get_active_cooldown("user-3")
        finally:
            store.close()

        assert cooldown is not None
        assert cooldown["reason"] == "Pause"
        assert "expires_at" in cooldown


def test_expired_cooldown_clears_itself():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "behaviour.sqlite"
        store = BehaviourStore(db_path)
        try:
            store.upsert_cooldown(user_id="user-4", minutes=0, reason="Short pause")
            cooldown = store.get_active_cooldown("user-4")
        finally:
            store.close()

        assert cooldown is None


def test_psychology_summary_returns_aggregates():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "behaviour.sqlite"
        store = BehaviourStore(db_path)
        try:
            store.record_psychology_snapshot(
                user_id="user-5",
                sentiment_score=-0.4,
                sentiment_label="NEGATIVE",
                psychology_score=40,
                psychology_level="CRITICAL",
                bias_flags=[{"bias": "EMOTIONAL_DISTRESS", "severity": "HIGH", "rationale": ""}],
                recommendations=[{"type": "COOLDOWN", "title": "Pause", "message": ""}]
            )
            store.record_psychology_snapshot(
                user_id="user-5",
                sentiment_score=0.2,
                sentiment_label="POSITIVE",
                psychology_score=70,
                psychology_level="STABLE",
                bias_flags=[],
                recommendations=[{"type": "REFLECTION", "title": "Journal", "message": ""}]
            )

            summary = store.fetch_psychology_summary("user-5", lookback_days=7)
        finally:
            store.close()

        assert summary["samples"] == 2
        assert summary["latest_level"] == "STABLE"
        assert summary["latest_score"] == 70
        assert summary["latest_sentiment"] == 0.2
        assert abs(summary["score_delta"] - 30.0) <= 1e-6
        assert abs(summary["sentiment_delta"] - 0.6) <= 1e-6
        assert summary["trend"] == "IMPROVING"
        assert summary["bias_frequencies"]["EMOTIONAL_DISTRESS"] == 1
        assert summary["recommendation_frequencies"]["COOLDOWN"] == 1
        assert abs(summary["average_score"] - 55.0) <= 1e-6
        assert abs(summary["average_sentiment"] - (-0.1)) <= 1e-6


def test_psychology_summary_empty_when_no_rows():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "behaviour.sqlite"
        store = BehaviourStore(db_path)
        try:
            summary = store.fetch_psychology_summary("user-unknown")
        finally:
            store.close()

        assert summary["samples"] == 0
        assert summary["average_score"] is None
        assert summary["trend"] is None
        assert summary["latest_score"] is None
        assert summary["latest_sentiment"] is None


def test_behaviour_insights_returns_metrics_and_benchmarks():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "behaviour.sqlite"
        store = BehaviourStore(db_path)
        try:
            envelope_success = {
                "metadata": {"user_id": "user-6", "prompt": "run plan"},
                "plan": {"plan_id": "plan-1"},
                "execution": {"status": "COMPLETED"},
            }
            envelope_failed = {
                "metadata": {"user_id": "user-peer", "prompt": "run plan"},
                "plan": {"plan_id": "plan-2"},
                "execution": {"status": "FAILED"},
            }

            store.update_from_envelope(envelope_success)
            store.update_from_envelope(envelope_failed)
            store.update_from_envelope(envelope_success)

            store.record_psychology_snapshot(
                user_id="user-6",
                sentiment_score=-0.2,
                sentiment_label="NEGATIVE",
                psychology_score=45,
                psychology_level="CAUTION",
                bias_flags=[{"bias": "REVENGE_TRADING", "severity": "HIGH", "rationale": "recent loss"}],
                recommendations=[],
                logged_at="2025-10-12T09:00:00+00:00",
            )
            store.record_psychology_snapshot(
                user_id="user-6",
                sentiment_score=0.1,
                sentiment_label="POSITIVE",
                psychology_score=55,
                psychology_level="STABLE",
                bias_flags=[{"bias": "REVENGE_TRADING", "severity": "MEDIUM", "rationale": "journaling"}],
                recommendations=[],
                logged_at="2025-10-12T12:00:00+00:00",
            )
            store.record_psychology_snapshot(
                user_id="user-peer",
                sentiment_score=0.1,
                sentiment_label="POSITIVE",
                psychology_score=70,
                psychology_level="STABLE",
                bias_flags=[{"bias": "OVERCONFIDENCE", "severity": "MEDIUM", "rationale": ""}],
                recommendations=[],
            )

            insights = store.fetch_behaviour_insights("user-6", lookback_days=30)
        finally:
            store.close()

        assert insights["metrics"]["prompts_total"] == 2
        assert insights["metrics"]["executions_total"] == 2
        assert insights["metrics"]["execution_rate"] == 1.0
        assert insights["cohort"]["users"] == 2
        assert "REVENGE_TRADING" in insights["mistakes"]["bias_counts"]
        assert insights["mistakes"]["negative_sentiment_rate"] == 0.5
        heatmap = insights["mistakes"]["bias_heatmap"]["REVENGE_TRADING"]
        assert heatmap["HIGH"] == 1
        assert heatmap["MEDIUM"] == 1
        assert insights["trends"]["samples"] >= 2
        assert insights["trends"]["score_direction"] == "UP"


def test_financial_psychology_scorecard_combines_dimensions():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "behaviour.sqlite"
        store = BehaviourStore(db_path)
        try:
            envelope = {
                "metadata": {"user_id": "user-score", "prompt": "assist"},
                "plan": {"plan_id": "plan-a"},
                "execution": {"status": "COMPLETED"},
            }
            store.update_from_envelope(envelope)
            store.update_from_envelope(envelope)

            store.record_psychology_snapshot(
                user_id="user-score",
                sentiment_score=-0.2,
                sentiment_label="NEGATIVE",
                psychology_score=48,
                psychology_level="CAUTION",
                bias_flags=[{"bias": "REVENGE_TRADING", "severity": "HIGH", "rationale": "loss spiral"}],
                recommendations=[],
                logged_at="2025-10-12T09:00:00+00:00",
            )
            store.record_psychology_snapshot(
                user_id="user-score",
                sentiment_score=0.3,
                sentiment_label="POSITIVE",
                psychology_score=66,
                psychology_level="STABLE",
                bias_flags=[{"bias": "REVENGE_TRADING", "severity": "MEDIUM", "rationale": "journaling"}],
                recommendations=[],
                logged_at="2025-10-12T12:00:00+00:00",
            )

            scorecard = store.fetch_financial_psychology_score("user-score")
        finally:
            store.close()

    assert scorecard["user_id"] == "user-score"
    assert 0 <= scorecard["score"] <= 100
    assert set(scorecard["dimensions"].keys()) == {"discipline", "emotional_resilience", "bias_variance"}
    assert scorecard["bias_events"]


def test_coach_settings_upsert_and_fetch_round_trip():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "behaviour.sqlite"
        store = BehaviourStore(db_path)
        try:
            store.upsert_coach_settings(
                user_id="coach-user",
                persona="strict_mentor",
                tone="direct",
                traits=["focused", "accountable"],
                language="en",
                follow_up_enabled=True,
                follow_up_frequency="weekly",
                follow_up_time="08:30",
                follow_up_topics=["journaling", "risk_review"],
            )
            settings = store.get_coach_settings("coach-user")
        finally:
            store.close()

    assert settings is not None
    assert settings["persona"]["name"] == "strict_mentor"
    assert settings["persona"]["tone"] == "direct"
    assert settings["persona"]["language"] == "en"
    assert "updated_at" in settings and settings["updated_at"] is not None

    follow_up = settings["follow_up"]
    assert follow_up["enabled"] is True
    assert follow_up["frequency"] == "weekly"
    assert follow_up["time"] == "08:30"
    assert follow_up["topics"] == ["journaling", "risk_review"]


def test_coach_settings_disable_resets_schedule():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "behaviour.sqlite"
        store = BehaviourStore(db_path)
        try:
            store.upsert_coach_settings(
                user_id="coach-disable",
                persona="upbeat_partner",
                tone="encouraging",
                traits=["supportive"],
                language=None,
                follow_up_enabled=True,
                follow_up_frequency="daily",
                follow_up_time="09:00",
                follow_up_topics=["gratitude"],
            )
            store.upsert_coach_settings(
                user_id="coach-disable",
                persona="upbeat_partner",
                tone="encouraging",
                traits=["supportive"],
                language=None,
                follow_up_enabled=False,
                follow_up_frequency="none",
                follow_up_time=None,
                follow_up_topics=[],
            )
            settings = store.get_coach_settings("coach-disable")
        finally:
            store.close()

    assert settings is not None
    follow_up = settings["follow_up"]
    assert follow_up["enabled"] is False
    assert follow_up["frequency"] == "none"
    assert follow_up["time"] is None
    assert follow_up["topics"] == []


def test_record_and_fetch_conversation_memory():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "behaviour.sqlite"
        store = BehaviourStore(db_path)
        try:
            store.record_conversation_memory(
                user_id="memory-user",
                prompt="اولین پیام",
                intent_name="Signal",
                sentiment_score=0.5,
                sentiment_label="POSITIVE",
                psychology_level="STABLE",
                accepted_recommendation=True,
                logged_at="2025-10-12T10:00:00+00:00",
            )
            store.record_conversation_memory(
                user_id="memory-user",
                prompt="دومین پیام",
                intent_name="Backtest",
                sentiment_score=-0.3,
                sentiment_label="NEGATIVE",
                psychology_level="CAUTION",
                accepted_recommendation=False,
                logged_at="2025-10-12T11:00:00+00:00",
            )

            memory = store.fetch_conversation_memory("memory-user", limit=5)
        finally:
            store.close()

    assert memory["overview"]["total_entries"] == 2
    assert memory["overview"]["accepted_recommendations"] == 1
    assert memory["overview"]["recent_mood"] == "CAUTIOUS"
    assert memory["items"][0]["intent_name"] == "Backtest"
    assert memory["items"][0]["mood_label"] == "CAUTIOUS"


def test_follow_up_queue_round_trip():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "behaviour.sqlite"
        store = BehaviourStore(db_path)
        try:
            scheduled_at = (datetime.now(tz=UTC) + timedelta(minutes=5)).isoformat()
            created = store.enqueue_follow_up(
                user_id="follow-user",
                scheduled_at=scheduled_at,
                template="coach_daily_check_in",
                context={"persona": {"name": "calm_coach"}},
            )
            assert created["status"] == "PENDING"

            pending = store.get_next_pending_follow_up("follow-user")
            assert pending is not None
            assert pending["id"] == created["id"]

            due = store.fetch_due_follow_ups(before=(datetime.now(tz=UTC) + timedelta(minutes=10)).isoformat())
            assert any(item["id"] == created["id"] for item in due)

            store.mark_follow_up_sent(created["id"], delivered_at=datetime.now(tz=UTC).isoformat())
            updated = store.get_follow_up_by_id(created["id"])
        finally:
            store.close()

    assert updated is not None
    assert updated["status"] == "SENT"
    assert updated["delivered_at"] is not None


def test_cancel_pending_follow_ups():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "behaviour.sqlite"
        store = BehaviourStore(db_path)
        try:
            scheduled_at = (datetime.now(tz=UTC) + timedelta(minutes=30)).isoformat()
            store.enqueue_follow_up(
                user_id="cancel-user",
                scheduled_at=scheduled_at,
                template="coach_follow_up",
            )
            cancelled_count = store.cancel_pending_follow_ups("cancel-user")
            pending_after = store.get_next_pending_follow_up("cancel-user")
        finally:
            store.close()

    assert cancelled_count == 1
    assert pending_after is None
