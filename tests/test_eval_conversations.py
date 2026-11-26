import json
import os
from contextlib import nullcontext
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from safe_mind.alerts.engine import SCORE_KEYS
from safe_mind.analysis import conversations
from safe_mind.api import eval_conversations
from safe_mind.api.conversation_usage import day_views, event_view, summarize_usage
from safe_mind.api.eval_simulation import (
    DatasetInput, TestDelivery as DeliveryRequest, deliver_test_alert, historical_snapshots,
    parse_dataset, simulation_report, start_simulation,
)
from safe_mind.core.config import settings
from safe_mind.main import app


def _event(day, status="completed", value=3, **extra):
    scores = dict.fromkeys(SCORE_KEYS, value) if status == "completed" else None
    return {
        "event_id": str(uuid4()), "day": day.isoformat(), "status": status, "scores": scores,
        "received_at": datetime.combine(day, datetime.min.time(), tzinfo=UTC), **extra,
    }


def test_dashboard_routes_require_auth_and_previous_usage_page_redirects(monkeypatch):
    monkeypatch.setattr(settings, "signal_store_provider", "mongodb")
    monkeypatch.setattr(settings, "eval_auth_username", "team")
    monkeypatch.setattr(settings, "eval_auth_password", "secret")
    client = TestClient(app)
    assert client.get("/eval").status_code == 401
    assert client.get("/eval/assets/dashboard.js").status_code == 401
    assert client.get("/eval/conversations/simulations").status_code == 401
    auth = ("team", "secret")
    page = client.get("/eval", auth=auth)
    assert page.status_code == 200
    assert page.headers["cache-control"] == "no-store"
    assert 'id: "known-user"' in page.text and 'id: "uid"' in page.text
    assert 'className: "sidebar"' in page.text and 'className: "workspace"' in page.text
    assert "/eval/assets/dashboard.js" in page.text
    asset = client.get("/eval/assets/dashboard.js", auth=auth)
    assert asset.status_code == 200 and asset.headers["cache-control"] == "no-store"
    assert "Message Archive" not in asset.text
    redirect = client.get("/eval/conversations/usage", auth=auth, follow_redirects=False)
    assert redirect.status_code == 307 and redirect.headers["location"] == "/eval"


def test_user_picker_lists_conversation_users_but_not_simulations(monkeypatch):
    conversation_uid = str(uuid4())
    monkeypatch.setattr(settings, "signal_store_provider", "mongodb")
    store = Mock()
    store.events.aggregate.return_value = [{"_id": conversation_uid}]
    store.db.app_users.find.return_value = [{"child_user_id": conversation_uid, "name": "Tester"}]
    monkeypatch.setattr(eval_conversations, "_store", lambda: store)
    assert eval_conversations.eval_users()["users"] == [
        {"id": conversation_uid, "name": "Tester", "last_day": None},
    ]
    assert store.events.aggregate.call_args.args[0][0] == {"$match": {"scope": {"$ne": "eval"}}}


def test_day_view_separates_partial_and_finalized_scores_and_delivery():
    uid = str(uuid4())
    day = date(2026, 11, 8)
    now = datetime(2026, 11, 9, 1, tzinfo=UTC)
    items = [
        _event(day, value=2, alert_eligible=True),
        _event(day, value=8, alert_eligible=False),
        _event(day, "pending", alert_eligible=True),
    ]
    open_row = {"day": day.isoformat(), "status": "open"}
    [waiting] = day_views(items, [open_row], start=day, end=day, now=now)
    assert waiting["status"] == "waiting" and waiting["pending"] == 1
    assert waiting["scores"]["risk"] == 5 and waiting["finalized_scores"] is None
    assert waiting["decision"] is None and waiting["deviations"] == {}

    snapshot = {
        "_id": f"{uid}:{day}", "user_id": uid, "day": day.isoformat(), "status": "finalized",
        "closed_at": now, "conversation_count": 1, "scores": dict.fromkeys(SCORE_KEYS, 2),
        "decision": {"should_send_push": True}, "delivery": "ready",
    }
    [closed] = day_views(items[:2], [snapshot], start=day, end=day, now=now)
    assert closed["scores"]["risk"] == 5 and closed["finalized_scores"]["risk"] == 2
    assert closed["finalized_count"] == 1 and closed["late"] == 1
    assert closed["decision"]["should_send_push"] and closed["delivery"] == "ready"


def test_usage_distinguishes_missing_tokens_and_preserves_intake_day_without_text():
    day = date(2026, 11, 8)
    event = _event(day, transcript="private", usage={
        "attempt_1": {"model": "gpt-6-luna", "mode": "batch"},
        "attempt_2": {"model": "gpt-6-luna", "mode": "batch", "input_tokens": 180,
                      "cached_input_tokens": 0, "output_tokens": 50, "raw": "private"},
    })
    event["received_at"] += timedelta(days=1)
    rows, totals = summarize_usage([event, _event(day, "pending")])
    assert rows[0]["day"] == "2026-11-09"
    assert totals["missing_usage"] == 1 and totals["awaiting_usage"] == 1
    assert totals["estimated_usd"] == pytest.approx(0.0000215)
    view = event_view(event)
    assert "private" not in repr(view)
    assert view["attempts"][0]["input_tokens"] is None
    assert view["attempts"][1]["cached_input_tokens"] == 0


def test_historical_run_uses_complete_days_and_alerts_after_three_deviations():
    first = date(2026, 1, 1)
    events = [_event(first + timedelta(days=offset), value=2 if offset < 10 else 8)
              for offset in range(13)]
    for offset, event in enumerate(events):
        event["scores"]["positive_emotion"] = 7 if offset < 10 else 3
        event["scores"]["risk"] = 2 if offset < 10 else 3
    run = {"_id": str(uuid4()), "created_at": datetime.now(UTC), "count": len(events)}
    snapshots = historical_snapshots(run, events)
    assert snapshots[-1]["decision"]["should_send_push"] is True
    assert all(not row["decision"]["should_send_push"] for row in snapshots[:-1])
    views = day_views(events, snapshots, start=first, end=first + timedelta(days=12),
                      now=run["created_at"])
    assert views[9]["deviations"] == {}
    assert views[-1]["deviations"]["positive_emotion"] == -4
    assert views[-1]["deviations"]["loneliness"] == 6
    assert "risk" not in views[-1]["deviations"]

    events[11] = _event(first + timedelta(days=11), "failed")
    snapshots = historical_snapshots(run, events)
    assert snapshots[11]["status"] == "incomplete" and "decision" not in snapshots[11]
    assert snapshots[-1]["decision"]["should_send_push"] is False

    events[11]["status"] = "pending"
    assert all(row["status"] == "waiting" for row in historical_snapshots(run, events))


def test_multiline_transcript_is_one_dataset_row_and_legacy_format_is_rejected():
    payload = DatasetInput(format="csv", dataset=(
        'timestamp,transcript\n2026-01-01T23:00:00-02:00,"Child: Hi\nAssistant: Hello"\n'
    ))
    [item] = parse_dataset(payload)
    assert item[0].date() == date(2026, 1, 2) and item[1].count("\n") == 1
    with pytest.raises(HTTPException) as error:
        parse_dataset(DatasetInput(format="csv", dataset="timestamp,message\n2026-01-01,hello"))
    assert error.value.status_code == 422


def test_simulation_delivery_requires_an_alert_and_a_new_claim(monkeypatch):
    from safe_mind.api import eval_simulation

    day = date(2026, 1, 13)
    decision = {
        "child_user_id": str(uuid4()), "target_day": day.isoformat(), "should_send_push": True,
        "reason": "test alert", "gate_window_days": 3, "required_deviation_days": 3,
    }
    snapshots = [{"day": day.isoformat(), "decision": decision}]
    monkeypatch.setattr(eval_simulation, "historical_snapshots", lambda *_: snapshots)
    send = Mock(return_value=SimpleNamespace(sent=True))
    monkeypatch.setattr(eval_simulation, "send_parent_whatsapp_alert", send)
    store = Mock()
    run = {"_id": decision["child_user_id"]}
    payload = DeliveryRequest(day=day, phone="+12025550100")
    assert deliver_test_alert(store, run, payload) == "sent"
    store.eval_runs.update_one.return_value.modified_count = 0
    with pytest.raises(HTTPException) as error:
        deliver_test_alert(store, run, payload)
    assert error.value.status_code == 409
    send.assert_called_once()
    with pytest.raises(HTTPException):
        deliver_test_alert(store, run, payload.model_copy(update={"day": day + timedelta(days=1)}))
    send.assert_called_once()


@pytest.mark.skipif(not os.getenv("SAFE_MIND_TEST_MONGO_URI"), reason="requires a MongoDB replica set")
def test_eval_batch_can_reopen_after_worker_imports_and_cleans_files(monkeypatch):
    from pymongo import MongoClient

    from safe_mind.storage.conversations import ConversationStore
    from safe_mind.storage.mongo_store import MongoSignalStore

    uri = os.environ["SAFE_MIND_TEST_MONGO_URI"]
    database = f"sm_eval_test_{uuid4().hex[:12]}"
    with MongoClient(uri) as mongo:
        try:
            legacy = MongoSignalStore(uri, database)
            legacy.initialize()
            store = ConversationStore(mongo[database])
            client = Mock()
            client.files.create.return_value.id = "test-input"
            client.batches.create.return_value.id = "test-batch"
            monkeypatch.setattr(conversations, "conversation_client", lambda: client)
            run_id = start_simulation(store, "batch", [
                (datetime(2026, 1, 1, tzinfo=UTC), "Child: Fake conversation."),
                (datetime(2026, 1, 1, tzinfo=UTC), "Child: Another fake conversation."),
            ])
            run = store.eval_runs.find_one({"_id": run_id})
            pending = simulation_report(store, run)
            assert [row["status"] for row in pending["conversations"]] == ["pending", "pending"]
            assert pending["days"][0]["status"] == "waiting"
            result_lines = [
                json.dumps({"custom_id": event["event_id"], "response": {"status_code": 200, "body": {
                    "status": "completed", "model": "gpt-6-luna",
                    "usage": {"input_tokens": 180, "output_tokens": 50},
                    "output": [{"type": "message", "content": [{
                        "type": "output_text", "text": json.dumps(dict.fromkeys(SCORE_KEYS, value)),
                    }]}],
                }}})
                for event, value in zip(pending["conversations"], (2, 8))
            ]
            client.batches.retrieve.return_value = SimpleNamespace(
                status="completed", output_file_id="test-output", error_file_id=None,
            )
            client.files.with_streaming_response.content.return_value = nullcontext(
                SimpleNamespace(iter_lines=lambda: iter(reversed(result_lines))),
            )
            now = datetime.now(UTC)
            assert conversations.poll_conversation_jobs(store, now + timedelta(minutes=3))["polled"] == 1
            assert conversations.poll_conversation_jobs(store, now + timedelta(minutes=9))["polled"] == 1
            report = simulation_report(store, store.eval_runs.find_one({"_id": run_id}))
            assert report["days"][0]["status"] == "finalized"
            assert report["days"][0]["finalized_scores"]["risk"] == 5
            assert report["totals"]["input_tokens"] == 360
            assert store.quotas.count_documents({}) == 0 and store.days.count_documents({}) == 0
            assert {call.args[0] for call in client.files.delete.call_args_list} == {"test-input", "test-output"}
            assert "Fake conversation" not in repr(report)
        finally:
            mongo.drop_database(database)
