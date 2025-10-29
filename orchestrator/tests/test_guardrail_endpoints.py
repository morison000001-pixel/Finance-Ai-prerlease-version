import math
from datetime import UTC, datetime
from typing import Any, Dict, List
from uuid import uuid4

from fastapi.testclient import TestClient

from orchestrator.behaviour import BehaviourStore
from orchestrator.conversation.api import app
from orchestrator.conversation.models import GuardrailPlanStatus


client = TestClient(app)


def _unique_db_path(tmp_path) -> str:
    return str(tmp_path / f"behaviour-{uuid4().hex}.db")


def test_guardrail_status_defaults_when_store_missing(monkeypatch):
    monkeypatch.delenv("AI_BEHAVIOUR_STORE_PATH", raising=False)

    response = client.get("/guardrail/status", params={"conversationId": "conv-default"})
    assert response.status_code == 200
    payload = response.json()

    assert payload["conversationId"] == "conv-default"
    assert payload["acknowledged"] is False
    assert payload["status"] == GuardrailPlanStatus.IDLE.value
    assert isinstance(payload["lastUpdated"], str)


def test_guardrail_acknowledge_persists_state_and_audit(monkeypatch, tmp_path):
    db_path = _unique_db_path(tmp_path)
    monkeypatch.setenv("AI_BEHAVIOUR_STORE_PATH", db_path)

    recorded_events: List[Dict[str, Any]] = []

    def fake_record_guardrail_event(
        *,
        conversation_id: str,
        event_type: str,
        event_timestamp: datetime,
        payload: Dict[str, Any],
        **_: Any,
    ) -> str:
        recorded_events.append(
            {
                "conversation_id": conversation_id,
                "event_type": event_type,
                "event_timestamp": event_timestamp,
                "payload": payload,
            }
        )
        return "evt-test"

    monkeypatch.setattr("orchestrator.conversation.api.audit.record_guardrail_event", fake_record_guardrail_event)

    timestamp_ms = int(datetime(2025, 1, 1, 12, 0, tzinfo=UTC).timestamp() * 1000)

    response = client.post(
        "/guardrail/acknowledge",
        json={
            "conversationId": "conv-ack",
            "acknowledged": True,
            "timestamp": timestamp_ms,
        },
    )
    assert response.status_code == 200
    payload = response.json()

    assert payload == {
        "conversationId": "conv-ack",
        "acknowledged": True,
        "acknowledgedAt": datetime.fromtimestamp(timestamp_ms / 1000, tz=UTC).isoformat(),
    }

    store = BehaviourStore.from_env()
    assert store is not None
    state = store.fetch_guardrail_state("conv-ack")
    assert state is not None
    assert state["acknowledged"] is True
    assert state["cooldown_active"] is False
    assert math.isclose(
        datetime.fromisoformat(state["updated_at"]).timestamp(),
        timestamp_ms / 1000,
        rel_tol=0,
        abs_tol=1,
    )

    assert recorded_events
    recorded = recorded_events[0]
    assert recorded["conversation_id"] == "conv-ack"
    assert recorded["event_type"] == "guardrail_acknowledged"
    assert recorded["payload"] == {"acknowledged": True}


def test_guardrail_override_updates_status_and_audit(monkeypatch, tmp_path):
    db_path = _unique_db_path(tmp_path)
    monkeypatch.setenv("AI_BEHAVIOUR_STORE_PATH", db_path)

    recorded_events: List[Dict[str, Any]] = []

    def fake_record_guardrail_event(
        *,
        conversation_id: str,
        event_type: str,
        event_timestamp: datetime,
        payload: Dict[str, Any],
        **_: Any,
    ) -> str:
        recorded_events.append(
            {
                "conversation_id": conversation_id,
                "event_type": event_type,
                "payload": payload,
            }
        )
        return "evt-override"

    monkeypatch.setattr("orchestrator.conversation.api.audit.record_guardrail_event", fake_record_guardrail_event)

    # Prime acknowledgement so override reads an existing state snapshot.
    client.post(
        "/guardrail/acknowledge",
        json={
            "conversationId": "conv-override",
            "acknowledged": True,
            "timestamp": int(datetime(2025, 1, 2, 12, 0, tzinfo=UTC).timestamp() * 1000),
        },
    )
    recorded_events.clear()

    response = client.post(
        "/guardrail/override",
        json={
            "conversationId": "conv-override",
            "reason": "cooldown",
        },
    )
    assert response.status_code == 200
    payload = response.json()

    assert payload["conversationId"] == "conv-override"
    assert payload["status"] == "pending"
    assert payload["overrideId"].startswith("ovr-")
    assert isinstance(payload["submittedAt"], str)
    assert payload["eventId"] == "evt-override"

    store = BehaviourStore.from_env()
    assert store is not None
    state = store.fetch_guardrail_state("conv-override")
    assert state is not None
    assert state["acknowledged"] is True
    assert state["plan_status"] == GuardrailPlanStatus.IN_PROGRESS.value

    status_response = client.get("/guardrail/status", params={"conversationId": "conv-override"})
    assert status_response.status_code == 200
    status_payload = status_response.json()
    assert status_payload["status"] == GuardrailPlanStatus.IN_PROGRESS.value
    assert status_payload["acknowledged"] is True

    assert recorded_events
    override_event = recorded_events[0]
    assert override_event["event_type"] == "override_requested"
    assert override_event["payload"]["status"] == "pending"


def test_guardrail_audit_endpoint_records_event(monkeypatch, tmp_path):
    db_path = _unique_db_path(tmp_path)
    monkeypatch.setenv("AI_BEHAVIOUR_STORE_PATH", db_path)

    captured: List[Dict[str, Any]] = []

    def fake_record_guardrail_event(
        *,
        conversation_id: str,
        event_type: str,
        event_timestamp: datetime,
        payload: Dict[str, Any],
        **_: Any,
    ) -> str:
        captured.append(
            {
                "conversation_id": conversation_id,
                "event_type": event_type,
                "payload": payload,
            }
        )
        return "evt-custom"

    monkeypatch.setattr("orchestrator.conversation.api.audit.record_guardrail_event", fake_record_guardrail_event)

    timestamp_ms = int(datetime(2025, 3, 3, 9, 30, tzinfo=UTC).timestamp() * 1000)

    response = client.post(
        "/audit/guardrail-event",
        json={
            "conversationId": "conv-audit",
            "eventType": "override_failed",
            "timestamp": timestamp_ms,
            "payload": {"reason": "timeout"},
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload == {"eventId": "evt-custom", "accepted": True}

    assert captured
    recorded = captured[0]
    assert recorded["conversation_id"] == "conv-audit"
    assert recorded["event_type"] == "override_failed"
    assert recorded["payload"] == {"reason": "timeout"}


def test_guardrail_history_returns_events(monkeypatch, tmp_path):
    db_path = _unique_db_path(tmp_path)
    monkeypatch.setenv("AI_BEHAVIOUR_STORE_PATH", db_path)

    store = BehaviourStore.from_env()
    assert store is not None

    store.record_guardrail_event(
        conversation_id="conv-history",
        event_id="evt-1",
        event_type="guardrail_acknowledged",
        event_timestamp="2025-01-01T00:00:00+00:00",
        payload={"acknowledged": True},
    )
    store.record_guardrail_event(
        conversation_id="conv-history",
        event_id="evt-2",
        event_type="override_requested",
        event_timestamp="2025-01-02T12:00:00+00:00",
        payload={"status": "pending"},
    )

    response = client.get("/guardrail/history", params={"conversationId": "conv-history", "limit": 10})
    assert response.status_code == 200

    payload = response.json()
    assert payload["conversationId"] == "conv-history"
    events = payload["events"]
    assert len(events) == 2
    assert events[0]["eventId"] == "evt-2"
    assert events[0]["payload"]["status"] == "pending"
    assert events[1]["eventId"] == "evt-1"


def test_guardrail_history_without_store(monkeypatch):
    monkeypatch.delenv("AI_BEHAVIOUR_STORE_PATH", raising=False)

    response = client.get("/guardrail/history", params={"conversationId": "conv-missing"})
    assert response.status_code == 200
    payload = response.json()
    assert payload == {"conversationId": "conv-missing", "events": []}


def test_guardrail_acknowledgements_audit_endpoint_filters(monkeypatch, tmp_path):
    db_path = _unique_db_path(tmp_path)
    monkeypatch.setenv("AI_BEHAVIOUR_STORE_PATH", db_path)

    store = BehaviourStore.from_env()
    assert store is not None

    store.record_guardrail_event(
        conversation_id="conv-a",
        event_id="evt-ack-1",
        event_type="guardrail_acknowledged",
        event_timestamp="2025-01-01T00:00:00+00:00",
        payload={"acknowledged": True},
    )
    store.record_guardrail_event(
        conversation_id="conv-a",
        event_id="evt-ack-2",
        event_type="guardrail_acknowledgement_revoked",
        event_timestamp="2025-01-02T00:00:00+00:00",
        payload={"acknowledged": False},
    )
    store.record_guardrail_event(
        conversation_id="conv-a",
        event_id="evt-override",
        event_type="override_requested",
        event_timestamp="2025-01-03T00:00:00+00:00",
        payload={"status": "pending"},
    )

    response = client.get("/guardrail/audit/acknowledgements")
    assert response.status_code == 200
    payload = response.json()

    events = payload["events"]
    assert len(events) == 2
    assert {event["eventType"] for event in events} == {
        "guardrail_acknowledged",
        "guardrail_acknowledgement_revoked",
    }


def test_guardrail_overrides_audit_endpoint_supports_filters(monkeypatch, tmp_path):
    db_path = _unique_db_path(tmp_path)
    monkeypatch.setenv("AI_BEHAVIOUR_STORE_PATH", db_path)

    store = BehaviourStore.from_env()
    assert store is not None

    store.record_guardrail_event(
        conversation_id="conv-o",
        event_id="evt-ov-1",
        event_type="override_requested",
        event_timestamp="2025-02-01T00:00:00+00:00",
        payload={"status": "pending"},
    )
    store.record_guardrail_event(
        conversation_id="conv-o",
        event_id="evt-ov-2",
        event_type="override_failed",
        event_timestamp="2025-02-01T01:00:00+00:00",
        payload={"status": "failed"},
    )
    store.record_guardrail_event(
        conversation_id="conv-x",
        event_id="evt-other",
        event_type="guardrail_acknowledged",
        event_timestamp="2025-02-02T00:00:00+00:00",
        payload={"acknowledged": True},
    )

    response = client.get(
        "/guardrail/audit/overrides",
        params={"conversationId": "conv-o", "limit": 1},
    )
    assert response.status_code == 200
    payload = response.json()

    assert payload["conversationId"] == "conv-o"
    events = payload["events"]
    assert len(events) == 1
    # Most recent override event should surface first due to DESC ordering.
    assert events[0]["eventId"] == "evt-ov-2"
    assert events[0]["eventType"] == "override_failed"
