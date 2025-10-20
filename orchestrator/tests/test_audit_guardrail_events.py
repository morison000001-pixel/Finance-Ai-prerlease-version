import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from orchestrator import audit
from orchestrator.behaviour import BehaviourStore


@pytest.mark.parametrize("publish", [True, False])
def test_record_guardrail_event_persists_log_and_store(monkeypatch, tmp_path, publish):
    db_path = tmp_path / "behaviour.db"
    monkeypatch.setenv("AI_BEHAVIOUR_STORE_PATH", str(db_path))

    published: list[dict] = []

    def fake_publish(event: dict) -> None:
        published.append(event)

    monkeypatch.setattr(audit, "publish_guardrail_event", fake_publish)

    timestamp = datetime(2024, 1, 1, 12, 30, tzinfo=UTC)
    payload = {"reason": "manual-override", "status": "acknowledged"}

    event_id = audit.record_guardrail_event(
        conversation_id="conv-123",
        event_type="GUARDRAIL_OVERRIDE",
        event_timestamp=timestamp,
        payload=payload,
        base_dir=tmp_path,
        publish=publish,
    )

    log_path = Path(tmp_path) / "guardrail-events.log.jsonl"
    assert log_path.exists(), "guardrail log file should be created"

    contents = log_path.read_text(encoding="utf-8").strip().splitlines()
    assert len(contents) == 1
    record = json.loads(contents[0])

    assert record["event_id"] == event_id
    assert record["conversation_id"] == "conv-123"
    assert record["event_type"] == "GUARDRAIL_OVERRIDE"
    assert record["payload"] == payload

    store = BehaviourStore.from_env()
    assert store is not None
    events = store.fetch_guardrail_events(conversation_id="conv-123")
    assert len(events) == 1
    stored = events[0]

    assert stored["event_id"] == event_id
    assert stored["payload"] == payload
    assert stored["event_timestamp"] == record["event_timestamp"]

    if publish:
        assert published and published[0]["event_id"] == event_id
    else:
        assert published == []
