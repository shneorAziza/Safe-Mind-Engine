import json
import os
from contextlib import nullcontext
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from safe_mind.alerts.engine import SCORE_KEYS
from safe_mind.analysis import conversations
from safe_mind.api import (
    app_access, conversation_usage, eval_conversations, eval_simulation, team_admin, team_session,
)
from safe_mind.core.config import settings
from safe_mind.main import create_app
from safe_mind.storage.conversations import AppSessionExpired, ConversationStore
from safe_mind.storage.mongo_store import MongoSignalStore

ORIGIN = "https://team.test"
HEADERS = {"Origin": ORIGIN}
SESSION = "/admin/api/session"
PARENTS = "/admin/api/parents"
RUNS = "/admin/api/eval/runs"
PHONE = "+12025550100"
START = date(2026, 1, 1)


def scenario():
    return [
        {"timestamp": f"{START + timedelta(days=i)}T{hour:02}:00:00Z",
         "transcript": f"Child: Synthetic test conversation {i}-{hour}."}
        for i in range(18) for hour in (9, 14, 19)
    ]


def test_guided_preview_validates_daily_coverage_and_expected_days():
    records = scenario()
    payload = eval_simulation.DatasetInput(
        format="json", dataset=json.dumps(records), scenario_start=START,
        expected_alert_days=[START + timedelta(days=14)],
    )
    preview = eval_conversations.preview_simulation(payload)
    assert preview["count"] == 54 and len(preview["days"]) == 18 and not preview["issues"]
    wrong = payload.model_copy(update={
        "dataset": json.dumps(records[1:]), "expected_alert_days": [START],
    })
    issues = eval_conversations.preview_simulation(wrong)["issues"]
    assert len(issues) == 2 and str(START) in issues[0]


@pytest.fixture
def team(monkeypatch):
    uri = os.getenv("SAFE_MIND_TEST_MONGO_URI")
    if not uri:
        pytest.skip("requires an isolated MongoDB replica set")
    database = "sm_team_test_" + uuid4().hex
    legacy = MongoSignalStore(uri, database)
    legacy.initialize()
    store = ConversationStore(legacy.conversation_database())
    for module in (team_admin, team_session, eval_conversations):
        monkeypatch.setattr(module, "get_conversation_store", lambda: store)
    monkeypatch.setattr(app_access, "get_signal_store", lambda: legacy)
    monkeypatch.setattr(settings, "signal_store_provider", "mongodb")
    monkeypatch.setattr(settings, "enable_eval_ui", True)
    monkeypatch.setattr(settings, "eval_auth_username", "staff")
    monkeypatch.setattr(settings, "eval_auth_password", "test-only-password")
    monkeypatch.setattr(settings, "openai_api_key", "mocked-key")
    monkeypatch.setattr(settings, "eval_auto_delivery", True)
    try:
        yield TestClient(create_app(), base_url=ORIGIN), store, legacy
    finally:
        store.db.client.drop_database(database)


def _login(http):
    response = http.post(SESSION, headers=HEADERS, json={
        "username": "staff", "password": "test-only-password",
    })
    assert response.status_code == 200
    assert {"HttpOnly", "Secure", "SameSite=lax"} <= set(response.headers["set-cookie"].split("; "))


def test_purge_is_confirmed_scoped_and_cannot_repopulate_from_late_work(team):
    http, store, legacy = team
    db = store.db
    access = app_access.get_app_access(legacy)
    access.add(PHONE, "Synthetic")
    approval = access.approval(PHONE)
    path = f"{PARENTS}/{approval}/purge"
    other = "+12025550101"
    access.add(other)
    now = datetime.now(UTC)
    ids = [str(uuid4()) for _ in range(3)]
    collections = [db.message_events, db.daily_signal_scores, db.user_baselines,
                   db.next_integration_mappings, db.parent_alert_decisions]
    for i, phone in enumerate([PHONE, "0012025550100", other]):
        uid = ids[i]
        legacy.upsert_app_user(child_user_id=uid, device_id=uuid4(), external_device_id=str(i),
                               name="Test", parent_phone=phone, token_hash=str(i) * 64)
        for collection in collections:
            collection.insert_one({"child_user_id": uid, "event_id": str(uuid4()), "day": "2026-01-01"})
        store.android_messages.insert_one({"_id": uid + ":turn"})
        store.quotas.insert_one({"_id": uid + ":2026-01-01", "used": 1})
        store.days.insert_one({"user_id": uid, "day": "2026-01-01", "delivery": "ready"})
        store.events.insert_one({"user_id": uid})
        store.jobs.insert_one({"user_id": uid, "status": "done"})
        db.app_login_challenges.insert_one({"id": str(i), "parent_phone": phone})
    store.events.insert_one({"user_id": ids[0], "scope": "eval"})
    event = str(uuid4())
    job = store.reserve(ids[0], {event: now}, "batch", now, 50, token_hash="0" * 64)
    store.jobs.update_one({"_id": job["_id"]}, {"$set": {
        "status": "pending", "file_id": "input", "batch_id": "batch",
    }})
    assert http.post(path, headers=HEADERS, json={"phone": PHONE}).status_code == 401
    _login(http)
    assert http.post(path, json={"phone": PHONE}).status_code == 403
    assert http.post(path, headers=HEADERS, json={"phone": other}).status_code == 409
    assert db.app_users.count_documents({}) == 3
    assert http.post(path, headers=HEADERS, json={"phone": PHONE}).json() == {
        "deleted_devices": 2, "pending_cleanup": 1,
    }
    assert not access.approval(PHONE) and access.approval(other)
    assert not access.create_challenge(PHONE, approval)
    assert db.app_login_challenges.distinct("parent_phone") == [other]
    for collection in [*collections, db.app_users]:
        assert collection.distinct("child_user_id") == [ids[2]]
    for collection in [store.quotas, store.android_messages]:
        assert all(row["_id"].startswith(ids[2] + ":") for row in collection.find())
        assert collection.count_documents({}) == 1
    assert store.days.distinct("user_id") == [ids[2]]
    assert store.events.count_documents({"scope": "eval"}) == 1
    assert store.events.distinct("user_id", {"scope": {"$ne": "eval"}}) == [ids[2]]
    assert store.jobs.distinct("user_id") == [ids[2]]

    access.add(PHONE)
    assert http.post(path, headers=HEADERS, json={"phone": PHONE}).status_code == 409
    assert access.approval(PHONE) != approval
    with pytest.raises(AppSessionExpired):
        store.reserve(ids[0], {event: now}, "batch", now, 50, token_hash="0" * 64)
    assert store.quotas.count_documents({}) == 1
    conversations._finish_job(store, job, ["input"])
    assert store.events.count_documents({}) == 2
    cleanup = store.jobs.find_one({"_id": job["_id"]})
    assert set(cleanup) == {"_id", "previous_status", "status", "created_at", "next_check_at", "file_id", "batch_id"}
    client = Mock()
    batch = client.batches.retrieve.return_value
    batch.id, batch.status = "batch", "in_progress"
    conversations._poll_job(store, cleanup, client, now)
    client.batches.cancel.assert_called_once_with("batch")
    assert store.jobs.find_one({"status": "purging"})
    batch.status, batch.output_file_id, batch.error_file_id = "cancelled", "output", "error"
    conversations._poll_job(store, cleanup, client, now)
    assert {call.args[0] for call in client.files.delete.call_args_list} == {"input", "output", "error"}
    client.files.with_streaming_response.content.assert_not_called()
    assert store.jobs.count_documents({}) == 1


def test_purge_rolls_back_profile_and_access_on_failure(team, monkeypatch):
    _, store, legacy = team
    access = app_access.get_app_access(legacy)
    access.add(PHONE)
    approval = access.approval(PHONE)
    uid = uuid4()
    legacy.upsert_app_user(child_user_id=uid, device_id=uuid4(), external_device_id="test",
                           name="Test", parent_phone=PHONE, token_hash="a" * 64)
    store.events.insert_one({"user_id": str(uid)})
    collection = type(store.events)
    delete = collection.delete_many

    def interrupt(self, *args, **kwargs):
        if self.name == "conversation_events":
            raise RuntimeError("simulated failure")
        return delete(self, *args, **kwargs)

    monkeypatch.setattr(collection, "delete_many", interrupt)
    with pytest.raises(RuntimeError, match="simulated failure"):
        access.purge(PHONE, approval)
    assert access.approval(PHONE) == approval
    assert legacy.get_app_user_by_child_user_id(uid) is not None
    assert store.events.count_documents({"user_id": str(uid)}) == 1


@pytest.mark.parametrize("state", ["uploading", "uploaded", "creating", "cleanup"])
def test_purge_reconciles_provider_files_without_submitting_or_importing(team, state):
    _, store, legacy = team
    access = app_access.get_app_access(legacy)
    access.add(PHONE)
    uid = uuid4()
    legacy.upsert_app_user(child_user_id=uid, device_id=uuid4(), external_device_id="test",
                           name="Test", parent_phone=PHONE, token_hash="a" * 64)
    now = datetime.now(UTC)
    job = store.reserve(str(uid), {"one": now}, "batch", now, 50)
    changes = {"status": state}
    expected = {"input"}
    if state != "uploading":
        changes["file_id"] = "input"
    if state == "cleanup":
        changes["files_to_delete"] = ["input", "output"]
        expected.add("output")
    store.jobs.update_one({"_id": job["_id"]}, {"$set": changes})
    access.purge(PHONE, access.approval(PHONE))
    client = Mock()
    client.files.list.return_value = [
        SimpleNamespace(filename=conversations._filename(job), id="input"),
        SimpleNamespace(filename="other.jsonl", id="other"),
    ]
    if state == "creating":
        client.batches.list.return_value = [SimpleNamespace(id="batch", metadata={"safemind_job": job["_id"]})]
        client.batches.retrieve.return_value = SimpleNamespace(
            status="completed", output_file_id="output", error_file_id=None,
        )
        expected.add("output")
    cleanup = store.jobs.find_one({"status": "purging"})
    client.files.delete.side_effect = conversations.TransportError("interrupted")
    with pytest.raises(conversations.TransportError):
        conversations._poll_job(store, cleanup, client, now)
    client.files.delete.side_effect = None
    conversations._poll_job(store, store.jobs.find_one({"status": "purging"}), client, now)
    assert store.jobs.count_documents({}) == 0
    assert {call.args[0] for call in client.files.delete.call_args_list} == expected
    client.batches.create.assert_not_called()
    client.files.with_streaming_response.content.assert_not_called()


def test_team_shell_session_parent_summary_and_revocation(team):
    http, store, legacy = team
    shell = http.get("/eval")
    assert shell.status_code == 200 and 'dir="rtl"' in shell.text
    assert "WWW-Authenticate" not in shell.headers
    assert http.get(PARENTS).status_code == 401
    assert "WWW-Authenticate" not in http.get(RUNS).headers
    _login(http)
    assert http.get(SESSION).status_code == 200
    payload = {"name": "הורה בדיקה", "phone": PHONE}
    assert http.post(PARENTS, json=payload).status_code == 403
    added = http.post(PARENTS, headers=HEADERS, json=payload)
    assert added.status_code == 201
    profile = PARENTS + "/" + added.json()["id"]
    assert http.get(profile).json()["status"] == "new"
    assert http.post(PARENTS, headers=HEADERS, json=payload).status_code == 409
    ids = [uuid4(), uuid4()]
    for index, uid in enumerate(ids):
        legacy.upsert_app_user(
            child_user_id=uid, device_id=uuid4(), external_device_id=f"synthetic-{index}",
            name="Child display name", parent_phone=PHONE, token_hash=str(index) * 64,
        )
    now = datetime.now(UTC)
    dataset = {"day": now.date().isoformat(), "received_at": now, "occurred_at": now}
    store.events.insert_many([
        {**dataset, "user_id": str(ids[0]), "event_id": str(uuid4()), "status": "completed",
         "scores": dict.fromkeys(SCORE_KEYS, 3), "usage": {"attempt_1": {
             "model": conversations.MODEL, "mode": "batch", "input_tokens": 5,
             "cached_input_tokens": 0, "output_tokens": 2,
         }}},
        {**dataset, "user_id": str(ids[1]), "event_id": str(uuid4()), "status": "failed",
         "usage": {"attempt_1": {"model": conversations.MODEL, "mode": "batch"}}},
        {**dataset, "user_id": str(ids[1]), "event_id": str(uuid4()), "status": "skipped"},
        {**dataset, "user_id": str(ids[1]), "event_id": str(uuid4()), "scope": "eval", "status": "failed"},
    ])
    store.days.insert_one({
        "user_id": str(ids[1]), "day": dataset["day"], "status": "incomplete", "delivery": "sent",
        "delivery_message_id": "mock-message", "decision": {"should_send_push": True},
    })
    result = http.get(profile).json()
    assert result["name"] == payload["name"] and result["status"] == "active"
    assert len(result["devices"]) == 2
    assert (result["conversations"], result["tokens"], result["usage_partial"], result["alerts"]) == (3, 7, True, 1)
    assert result["estimated_usd"] == pytest.approx(0.00000075) and result["cost_partial"]
    assert "token_hash" not in json.dumps(result) and "Child display name" not in json.dumps(result)
    details = http.get(profile + "/day", params={"device": str(ids[0]), "day": dataset["day"]})
    assert details.status_code == 200 and details.json()["conversations"][0]["scores"]["risk"] == 3
    assert http.delete(profile, headers=HEADERS).json()["revoked_devices"] == 2
    assert http.get(profile).status_code == 404
    assert store.events.count_documents({}) == 4
    new_id = http.post(PARENTS, headers=HEADERS, json=payload).json()["id"]
    assert new_id != added.json()["id"]
    assert http.get(PARENTS + "/" + new_id).json()["status"] == "disconnected"
    assert http.post(SESSION + "/logout", headers=HEADERS).status_code == 200
    assert http.get(PARENTS).status_code == 401
    assert store.db.team_sessions.count_documents({}) == 0


def test_parent_cost_groups_by_pricing_tier_before_adding_usage(team):
    _, store, _ = team
    user, unpriced_user = "cost-test", "unpriced-test"
    known = [
        {"model": conversations.MODEL, "mode": mode, "input_tokens": tokens,
         "output_tokens": 45, "cached_input_tokens": 10}
        for mode, tokens in [("batch", 150_000), ("batch", 150_000), ("batch", 300_000), ("direct", 200)]
    ]
    unknown = {**known[0], "model": "unpriced-model"}
    store.events.insert_many([
        {"user_id": user, "usage": {f"attempt_{index}": entry
         for index, entry in enumerate([*known, unknown], 1)}},
        {"user_id": user, "scope": "eval", "usage": {"attempt_1": known[0]}},
        {"user_id": unpriced_user, "usage": {"attempt_1": unknown}},
    ])
    totals = team_admin._device_costs(store, [user, unpriced_user])
    assert totals[user]["estimated_usd"] == pytest.approx(
        sum(conversation_usage.estimated_cost(entry) for entry in known),
    )
    assert totals[user]["cost_partial"]
    assert totals[unpriced_user] == {"estimated_usd": None, "cost_partial": True}


def test_parent_baseline_uses_first_ten_finalized_days_across_ranges(team):
    http, store, legacy = team
    _login(http)
    added = http.post(PARENTS, headers=HEADERS, json={"name": "Synthetic parent", "phone": PHONE})
    timeline = PARENTS + "/" + added.json()["id"] + "/timeline"
    devices = [uuid4(), uuid4()]
    for index, device in enumerate(devices):
        legacy.upsert_app_user(
            child_user_id=device, device_id=uuid4(), external_device_id=f"baseline-{index}",
            name="Synthetic device", parent_phone=PHONE, token_hash=str(index) * 64,
        )
        store.days.insert_many([
            {
                "_id": f"{device}:{offset}", "user_id": str(device),
                "day": (START + timedelta(days=offset)).isoformat(),
                "closed_at": datetime(2026, 2, 1, tzinfo=UTC), "conversation_count": 1,
                "status": "incomplete" if offset == 2 else "finalized",
                "scores": dict.fromkeys(SCORE_KEYS, 2 if offset <= 10 else 8),
                "decision": {"should_send_push": False, "reason": "below_gate"},
            }
            for offset in range(13 if index == 0 else 4)
        ])

    def report(device, start, end):
        response = http.get(timeline, params={"device": str(device), "start": start, "end": end})
        assert response.status_code == 200
        return response.json()

    expected = {"scores": dict.fromkeys(SCORE_KEYS, 2), "complete_days": 10, "required_days": 10}
    early = report(devices[0], "2026-01-01", "2026-01-04")
    assert early["baseline"] == expected
    assert all(day["baseline"] is None for day in early["days"])
    assert not early["days"][2]["is_baseline_day"]
    late = report(devices[0], "2026-01-11", "2026-01-13")
    assert late["baseline"] == expected
    assert late["days"][0]["is_baseline_day"] and not late["days"][1]["is_baseline_day"]
    assert late["days"][1]["finalized_scores"]["risk"] == 8
    assert late["days"][1]["deviations"]["risk"] == 6
    incomplete = report(devices[1], "2026-01-01", "2026-01-04")
    assert incomplete["baseline"] == {"scores": None, "complete_days": 3, "required_days": 10}


def test_login_attempt_limit_persists_between_requests(team):
    http, _, _ = team
    for _ in range(team_session.MAX_LOGIN_ATTEMPTS):
        assert http.post(SESSION, headers=HEADERS, json={
            "username": "staff", "password": "wrong",
        }).status_code == 401
    assert http.post(SESSION, headers=HEADERS, json={
        "username": "staff", "password": "test-only-password",
    }).status_code == 429


def test_auto_delivery_does_not_send_without_a_decision(team, monkeypatch):
    _, store, _ = team
    run_id = eval_simulation.start_simulation(
        store, "direct", [(datetime.now(UTC), "Child: Fictional conversation.")],
        delivery_phone=PHONE,
    )
    store.events.update_one(
        {"user_id": run_id},
        {"$set": {"status": "completed", "scores": dict.fromkeys(SCORE_KEYS, 3)}},
    )
    send = Mock(side_effect=AssertionError("The engine did not choose to alert"))
    monkeypatch.setattr(eval_simulation, "send_parent_whatsapp_alert", send)
    assert eval_simulation.process_auto_delivery(store)["eval_whatsapp_accepted"] == 0
    send.assert_not_called()
    saved = store.eval_runs.find_one({"_id": run_id})
    assert not saved["auto_delivery_pending"] and "delivery_phone" not in saved


def _scored(index):
    scores = dict.fromkeys(SCORE_KEYS, 2)
    if 36 <= index < 45:
        scores.update(loneliness=7, anxiety_stress=7, hopelessness=7)
    return {
        "status": "completed", "model": conversations.MODEL, "usage": {"input_tokens": 7, "output_tokens": 3},
        "output": [{"type": "message", "content": [{"type": "output_text", "text": json.dumps(scores)}]}],
    }


@pytest.mark.parametrize("mode", ["direct", "batch"])
def test_full_guided_run_and_automatic_delivery(team, monkeypatch, mode):
    http, store, _ = team
    _login(http)
    provider = Mock()
    monkeypatch.setattr(conversations, "conversation_client", lambda: provider)
    payload = {"format": "json", "dataset": json.dumps(scenario()), "mode": mode, "prepare_only": True,
               "scenario_start": str(START), "expected_alert_days": [str(START + timedelta(days=13))],
               "delivery_phone": PHONE, "delivery_confirmed": True}
    assert http.post(RUNS, headers=HEADERS, json={**payload, "delivery_confirmed": False}).status_code == 422
    response = http.post(RUNS, headers=HEADERS, json=payload)
    assert response.status_code == 202
    run_id = response.json()["id"]
    path = RUNS + "/" + run_id
    provider.files.create.assert_not_called()
    assert http.get(path).json()["finished"] == 0
    assert http.get(RUNS).json()["runs"][0]["id"] == run_id
    assert http.post(path + "/continue", headers=HEADERS, json={
        "format": "json", "dataset": json.dumps(scenario()[:-1]),
    }).status_code == 409
    if mode == "batch":
        provider.files.create.return_value.id = "input"
        provider.batches.create.return_value.id = "batch"
        assert http.post(path + "/continue", headers=HEADERS, json=payload).json()["processed"]
        events = store.eval_events(run_id)
        provider.batches.retrieve.return_value = SimpleNamespace(
            status="completed", output_file_id="output", error_file_id=None,
        )
        lines = [json.dumps({"custom_id": event["event_id"],
                             "response": {"status_code": 200, "body": _scored(i)}})
                 for i, event in enumerate(events)]
        provider.files.with_streaming_response.content.return_value = nullcontext(
            SimpleNamespace(iter_lines=lambda: iter(lines)),
        )
        assert conversations.poll_conversation_jobs(store, datetime.now(UTC) + timedelta(minutes=3))["polled"] == 1
    else:
        provider.responses.create.side_effect = [
            SimpleNamespace(model_dump=lambda i=i: _scored(i)) for i in range(54)
        ]
        for _ in range(54):
            assert http.post(path + "/continue", headers=HEADERS, json=payload).json()["processed"]
    assert not http.post(path + "/continue", headers=HEADERS, json=payload).json()["processed"]
    report = http.get(path).json()
    day = str(START + timedelta(days=14))
    assert report["finished"] == 54 and report["totals"]["input_tokens"] == 378
    assert [row["day"] for row in report["days"] if (row["decision"] or {}).get("should_send_push")] == [day]
    assert report["expected_alert_days"] != [day] and PHONE not in json.dumps(report)
    send = Mock(return_value=SimpleNamespace(sent=True, message_id="mock-provider-id"))
    monkeypatch.setattr(eval_simulation, "send_parent_whatsapp_alert", send)
    assert eval_simulation.process_auto_delivery(store)["eval_whatsapp_accepted"] == 1
    assert eval_simulation.process_auto_delivery(store)["eval_whatsapp_accepted"] == 0
    assert send.call_args.kwargs["contact"].parent_phone == PHONE
    assert store.eval_runs.find_one({"_id": run_id}).get("delivery_phone") is None
    assert next(row for row in http.get(path).json()["days"] if row["day"] == day)["delivery"] == "sent"
    assert store.quotas.count_documents({}) == 0 and store.days.count_documents({}) == 0
