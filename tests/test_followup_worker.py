import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

from orchestrator.behaviour import BehaviourStore
from orchestrator.followup_worker import FollowUpWorker


def _make_store(tmpdir: Path) -> BehaviourStore:
    return BehaviourStore(tmpdir / "behaviour.sqlite")


def test_followup_worker_marks_sent_when_dispatcher_succeeds():
    with tempfile.TemporaryDirectory() as tmpdir:
        store = _make_store(Path(tmpdir))
        try:
            scheduled_at = (datetime.now(tz=UTC) - timedelta(minutes=1)).isoformat()
            created = store.enqueue_follow_up(
                user_id="worker-user",
                scheduled_at=scheduled_at,
                template="coach_daily_check_in",
                context={"persona": {"name": "calm_coach"}},
            )

            dispatched_ids = []

            def dispatcher(record):
                dispatched_ids.append(record["id"])
                return True

            worker = FollowUpWorker(store=store, dispatcher=dispatcher, batch_size=5)
            delivered = worker.run_once()
        finally:
            store.close()

    assert dispatched_ids == [created["id"]]
    assert delivered and delivered[0]["status"] == "SENT"
    assert delivered[0]["delivered_at"] is not None


def test_followup_worker_respects_dry_run():
    with tempfile.TemporaryDirectory() as tmpdir:
        store = _make_store(Path(tmpdir))
        try:
            scheduled_at = (datetime.now(tz=UTC) - timedelta(minutes=5)).isoformat()
            created = store.enqueue_follow_up(
                user_id="worker-user",
                scheduled_at=scheduled_at,
                template="coach_follow_up",
            )

            worker = FollowUpWorker(
                store=store,
                dispatcher=lambda record: True,
                batch_size=1,
                auto_mark_sent=False,
            )
            worker.run_once()
            after = store.get_follow_up_by_id(created["id"])
        finally:
            store.close()

    assert after is not None
    assert after["status"] == "PENDING"
    assert after["delivered_at"] is None


def test_followup_worker_skips_when_dispatcher_returns_false():
    with tempfile.TemporaryDirectory() as tmpdir:
        store = _make_store(Path(tmpdir))
        try:
            scheduled_at = (datetime.now(tz=UTC) - timedelta(minutes=2)).isoformat()
            created = store.enqueue_follow_up(
                user_id="worker-user",
                scheduled_at=scheduled_at,
                template="coach_follow_up",
            )

            worker = FollowUpWorker(
                store=store,
                dispatcher=lambda record: False,
                batch_size=1,
            )
            worker.run_once()
            after = store.get_follow_up_by_id(created["id"])
        finally:
            store.close()

    assert after is not None
    assert after["status"] == "PENDING"
