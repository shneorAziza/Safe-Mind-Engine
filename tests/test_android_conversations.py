import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pymongo import MongoClient

from safe_mind.alerts.conversation_days import finalize_conversation_days
from safe_mind.alerts.engine import SCORE_KEYS
from safe_mind.analysis import conversations
from safe_mind.analysis.android_transcripts import CapturedTurn, group_turns, rebuild_unit
from safe_mind.api import app_auth
from safe_mind.api.conversation_usage import estimated_cost, usage_report
from safe_mind.core.config import LUNA_CONTEXT_TOKENS, settings
from safe_mind.main import app
from safe_mind.storage.conversations import ConversationStore, alert_cutoff

NOW = datetime(2026, 11, 22, 0, 3, tzinfo=UTC)
DAY = NOW.date()
PATH = "/v1/app/messages"
CHATGPT = "com.openai.chatgpt"
GEMINI = "com.google.android.apps.bard"
SCORES = dict.fromkeys(SCORE_KEYS, 3)


def _turn(text, *, at=NOW, source=CHATGPT, sender="user"):
    return CapturedTurn.from_message(at, source, sender, text)


def _message(key, text="Synthetic turn", *, at=NOW, source=CHATGPT, sender="user"):
    return {
        "messageId": key, "text": text, "timestamp": int(at.timestamp() * 1000),
        "sourceType": "accessibility", "sourceApp": source, "sender": sender,
    }


def _post(client, *messages):
    return client.post(PATH, json={"deviceId": "device", "messages": messages})


@pytest.fixture
def replica_store():
    uri = os.getenv("SAFE_MIND_TEST_MONGO_URI")
    if not uri:
        pytest.skip("requires a MongoDB replica set")
    name = f"sm_android_test_{uuid4().hex}"
    with MongoClient(uri, serverSelectionTimeoutMS=5000) as mongo:
        try:
            yield ConversationStore(mongo[name])
        finally:
            mongo.drop_database(name)


@pytest.fixture
def android_client(monkeypatch, replica_store):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW

    user = SimpleNamespace(child_user_id=uuid4(), external_device_id="device", token_hash="a" * 64)
    replica_store.db.app_users.insert_one({"child_user_id": str(user.child_user_id), "token_hash": user.token_hash})
    monkeypatch.setattr(app_auth, "datetime", Clock)
    monkeypatch.setattr(app_auth, "get_conversation_store", lambda: replica_store)
    monkeypatch.setattr(settings, "conversation_mode", "batch")
    monkeypatch.setattr(settings, "conversation_app_grouping", True)
    monkeypatch.setattr(settings, "signal_store_provider", "mongodb")
    monkeypatch.setitem(app.dependency_overrides, app_auth.require_app_user, lambda: user)
    return TestClient(app), str(user.child_user_id)


def test_groups_by_source_and_capture_day_with_stable_order_and_redaction():
    earlier = NOW - timedelta(minutes=5)
    turns = {
        "assistant": _turn("מה שלומך?", sender="assistant"),
        "child": _turn("My synthetic email is child@example.test", at=NOW - timedelta(seconds=1)),
        "unknown": _turn("Other Gemini turn", source=GEMINI, sender="unknown"),
        "yesterday": _turn("Previous UTC day", at=earlier),
        "child-again": _turn("All right", at=NOW),
    }
    units = group_turns(turns, conversations.transcript_byte_budget(LUNA_CONTEXT_TOKENS))
    assert len(units) == 3
    assert units[0].occurred_at.date() == earlier.date()
    assert units[1].transcript.splitlines() == [
        'Child: "My synthetic email is [EMAIL]"', 'Assistant: "מה שלומך?"', 'Child: "All right"',
    ]
    assert units[2].transcript == 'Unknown: "Other Gemini turn"\n'


def test_long_unit_and_fallback_splits_are_lossless_and_reproducible():
    turns = {"one": _turn("ש" * 8000), "two": _turn("🙂" * 8000, sender="assistant")}
    units = group_turns(turns, conversations.transcript_byte_budget(LUNA_CONTEXT_TOKENS))
    assert len(units) == 1 and len(units[0].transcript) > 10_000

    budget = conversations.transcript_byte_budget(8192)
    parts = group_turns(turns, budget)
    assert len(parts) > 2
    recovered = {key: "" for key in turns}
    for unit in parts:
        assert len(unit.transcript.encode()) <= budget
        assert rebuild_unit(unit.event_id, unit.members, turns, budget) == unit.transcript
        for line, member in zip(unit.transcript.splitlines(), unit.members):
            recovered[member["id"]] += json.loads(line.split(": ", 1)[1])
    assert recovered == {key: turn.text for key, turn in turns.items()}
    changed = {**turns, "one": _turn("א" * 8000)}
    assert rebuild_unit(parts[0].event_id, parts[0].members, changed, budget) is None


def test_long_context_cost_uses_provider_usage_per_attempt():
    usage = {
        "model": conversations.MODEL, "mode": "batch", "input_tokens": 273_000,
        "cached_input_tokens": 3000, "output_tokens": 100,
    }
    assert estimated_cost(usage) == pytest.approx((270_000 * .10 + 3000 * .01 + 100 * .375) / 1e6)


def test_late_result_does_not_change_saved_coverage_or_decision(replica_store):
    user_id = str(uuid4())
    keys = [uuid4().hex for _ in range(3)]
    job = replica_store.reserve(user_id, dict.fromkeys(keys, NOW), "batch", NOW, 50)
    usage = {"model": conversations.MODEL, "mode": "batch"}
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(lambda key: replica_store.finish_event(job, key, SCORES, usage), keys[:2])) == [None, None]
    cutoff = alert_cutoff(DAY)
    assert finalize_conversation_days(replica_store, cutoff, coverage_enabled=True)["waiting"] == 1
    assert finalize_conversation_days(replica_store, cutoff + timedelta(hours=26), coverage_enabled=True)["finalized"] == 1
    closed = replica_store.days.find_one({"user_id": user_id})
    assert closed["coverage"] == {"eligible": 3, "scored": 2, "missing": {"missing_at_deadline": 1}}
    replica_store.finish_event(job, keys[2], dict.fromkeys(SCORE_KEYS, 8), usage)
    replica_store.finish_event(job, keys[2], None, usage)
    assert replica_store.days.find_one({"user_id": user_id}) == closed
    summary = usage_report(replica_store, user_id, DAY, DAY)["days"][0]
    assert summary["completed"] == 3
    assert summary["coverage"] == closed["coverage"]
    assert summary["scores"] == SCORES


def test_android_batch_ack_quota_overlap_and_incomplete_days(monkeypatch, replica_store, android_client):
    http, user_id = android_client
    monkeypatch.setattr(settings, "conversation_daily_limit", 1)
    provider = Mock()
    provider.files.create.return_value.id = "synthetic-upload"
    provider.batches.create.return_value.id = "synthetic-batch"
    monkeypatch.setattr(conversations, "conversation_client", lambda: provider)
    yesterday = NOW - timedelta(minutes=5)
    phone = "0501234567"
    messages = [
        _message("b", "Synthetic assistant", at=yesterday + timedelta(seconds=1), sender="assistant"),
        _message("a", f"Synthetic phone {phone}", at=yesterday),
        _message("c", source=GEMINI),
    ]
    response = _post(http, *messages)
    assert response.status_code == 202
    body = response.json()
    assert (body["received"], body["accepted"]) == (3, 2)
    first, second, skipped = body["events"]
    assert first["eventId"] == second["eventId"]
    assert skipped["status"] == "skipped"
    assert skipped["reason"] == "daily_conversation_limit"
    assert http.get(f'{PATH}/{skipped["eventId"]}').json()["status"] == "skipped"
    provider.files.create.assert_called_once()
    uploaded = [json.loads(line) for line in provider.files.create.call_args.kwargs["file"][1].splitlines()]
    assert len(uploaded) == 1
    assert uploaded[0]["body"]["input"].splitlines() == [
        'Child: "Synthetic phone [PHONE]"', 'Assistant: "Synthetic assistant"',
    ]
    assert _post(http, *messages).json() == body

    overlap = _post(http, messages[0], _message("d", "New turn"))
    assert overlap.status_code == 202
    assert overlap.json()["events"][0]["eventId"] == first["eventId"]
    assert overlap.json()["events"][1]["status"] == "skipped"
    provider.files.create.assert_called_once()
    job = replica_store.jobs.find_one()
    replica_store.finish_event(
        job, first["eventId"], SCORES, {"model": conversations.MODEL, "mode": "batch"},
    )
    assert replica_store.quotas.find_one({"_id": f"{user_id}:{DAY}"})["used"] == 1
    for collection in (replica_store.events, replica_store.jobs, replica_store.android_messages):
        stored = str(list(collection.find()))
        assert phone not in stored and "[PHONE]" not in stored and "Synthetic assistant" not in stored

    assert finalize_conversation_days(replica_store, alert_cutoff(DAY)) == {
        "finalized": 1, "incomplete": 0, "waiting": 1,
    }
    assert finalize_conversation_days(
        replica_store, alert_cutoff(DAY) + timedelta(hours=26),
    )["incomplete"] == 1
    report = usage_report(replica_store, user_id, DAY, DAY)["days"][0]
    assert report["incomplete_reasons"] == {"daily_conversation_limit": 2}
    assert report["decision"] is None
    assert (report["pending"], report["failed"], report["skipped"]) == (0, 0, 2)
    day_key = f"{user_id}:{DAY}"
    before = replica_store.days.find_one({"_id": day_key})
    _, late, _ = replica_store.reserve_android(
        user_id, {"late": _turn("Late turn")}, "batch",
        alert_cutoff(DAY) + timedelta(hours=27), 1, 10_000,
    )
    late_event = replica_store.get_events(user_id, late["late"])[late["late"][0]]
    assert not late_event["alert_eligible"]
    assert replica_store.days.find_one({"_id": day_key}) == before


def test_batch_failure_retries_only_complete_original_membership(monkeypatch, replica_store, android_client):
    http, user_id = android_client
    provider = Mock()
    provider.files.create.return_value.id = "synthetic-upload"
    provider.batches.create.return_value.id = "synthetic-batch"
    monkeypatch.setattr(conversations, "conversation_client", lambda: provider)
    a, b = _message("a", "One"), _message("b", "Two", sender="assistant")
    initial = _post(http, a, b)
    assert initial.status_code == 202
    event_id = initial.json()["events"][0]["eventId"]
    first_job = replica_store.jobs.find_one()
    replica_store.finish_event(first_job, event_id, None, {"model": conversations.MODEL, "mode": "batch"})
    status = http.get(f"{PATH}/{event_id}").json()
    assert status["status"] == "failed" and status["retryable"]
    assert _post(http, a).json()["events"][0]["status"] == "failed"
    provider.files.create.assert_called_once()
    assert _post(http, b, a).json()["events"][0]["eventId"] == event_id
    retry_job = replica_store.jobs.find_one({"_id": {"$ne": first_job["_id"]}})
    assert retry_job["attempts"] == {event_id: 2}
    replica_store.finish_event(retry_job, event_id, None, {"model": conversations.MODEL, "mode": "batch"})
    terminal = _post(http, a, b, _message("c", source=GEMINI))
    assert terminal.status_code == 202
    assert [event["status"] for event in terminal.json()["events"]] == ["failed", "failed", "accepted"]
    assert replica_store.quotas.find_one({"_id": f"{user_id}:{DAY}"})["used"] == 2
    assert provider.files.create.call_count == 3
    finalize_conversation_days(replica_store, alert_cutoff(DAY) + timedelta(hours=26))
    day = replica_store.days.find_one({"user_id": user_id})
    assert day["status"] == "incomplete" and "decision" not in day
    assert day["incomplete_reasons"] == {"processing_failed": 1, "missing_at_deadline": 1}


def test_concurrent_overlapping_reservations_across_intake_days(replica_store):
    user_id = str(uuid4())
    earlier = NOW - timedelta(minutes=5)
    inputs = [
        ({"shared": _turn("Shared"), "a": _turn("A")}, NOW),
        ({"shared": _turn("Shared"), "b": _turn("B")}, earlier),
    ]

    def reserve(entry):
        turns, now = entry
        return replica_store.reserve_android(user_id, turns, "direct", now, 50, 10_000)

    with ThreadPoolExecutor(max_workers=2) as workers:
        left, right = list(workers.map(reserve, inputs))
    assert left[1]["shared"] == right[1]["shared"]
    assert len(left[0]["attempts"]) == len(right[0]["attempts"]) == 1
    assert replica_store.android_messages.count_documents({}) == 3
    assert replica_store.events.count_documents({"user_id": user_id}) == 2
    assert sum(row["used"] for row in replica_store.quotas.find()) == 2


def test_direct_split_and_partial_message_ack(monkeypatch, replica_store, android_client):
    http, _ = android_client
    monkeypatch.setattr(settings, "conversation_mode", "direct")
    monkeypatch.setattr(settings, "conversation_daily_limit", 1)
    monkeypatch.setattr(settings, "conversation_app_context_tokens", 8192)
    provider = Mock()
    provider.responses.create.return_value.model_dump.return_value = {
        "status": "completed", "output": [
            {"type": "message", "content": [{"type": "output_text", "text": json.dumps(SCORES)}]},
        ],
    }
    monkeypatch.setattr(conversations, "conversation_client", lambda: provider)
    result = _post(http, _message("a", "ש" * 8000))
    assert result.status_code == 202
    body = result.json()
    assert body["received"] == 1 and body["accepted"] == 0
    row, = body["events"]
    assert row["status"] == "skipped" and row["storedSignal"]["stored"] is False
    assert [http.get(f"{PATH}/{key}").json()["status"] for key in row["eventIds"]] == [
        "completed", "skipped", "skipped",
    ]
    provider.responses.create.assert_called_once()


def test_direct_transient_failure_then_terminal_ack(monkeypatch, replica_store, android_client):
    http, user_id = android_client
    monkeypatch.setattr(settings, "conversation_mode", "direct")
    provider = Mock()
    provider.responses.create.return_value.model_dump.return_value = {"status": "failed"}
    monkeypatch.setattr(conversations, "conversation_client", lambda: provider)
    message = _message("a")
    first = _post(http, message)
    assert first.status_code == 503 and first.headers["Retry-After"] == "120"
    second = _post(http, message)
    assert second.status_code == 202
    assert second.json()["accepted"] == 0 and second.json()["events"][0]["status"] == "failed"
    assert _post(http, message).json() == second.json()
    assert provider.responses.create.call_count == 2
    assert replica_store.quotas.find_one({"_id": f"{user_id}:{DAY}"})["used"] == 1


def test_grouping_setting_keeps_full_transcript_client_and_disabled_android_compatible(monkeypatch):
    user = SimpleNamespace(child_user_id=uuid4(), external_device_id="device", token_hash="a" * 64)
    monkeypatch.setitem(app.dependency_overrides, app_auth.require_app_user, lambda: user)
    store = Mock()
    store.reserve.return_value = None
    store.get_events.side_effect = lambda uid, keys: {key: {"status": "pending"} for key in keys}
    monkeypatch.setattr(app_auth, "get_conversation_store", lambda: store)
    monkeypatch.setattr(settings, "conversation_mode", "batch")
    http = TestClient(app)
    for enabled, msg in [
        (True, {"text": "Complete transcript", "timestamp": int(NOW.timestamp() * 1000)}),
        (False, _message("plain")),
    ]:
        monkeypatch.setattr(settings, "conversation_app_grouping", enabled)
        response = _post(http, msg)
        assert response.status_code == 202 and response.json()["accepted"] == 1
        assert "eventIds" not in response.json()["events"][0]
    store.reserve_android.assert_not_called()
