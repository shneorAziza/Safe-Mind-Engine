import json
import os
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from httpx import ReadTimeout
from openai import BadRequestError
from fastapi.testclient import TestClient

from safe_mind import lambda_conversations
from safe_mind.alerts.conversation_days import finalize_conversation_days
from safe_mind.alerts.engine import SCORE_KEYS
from safe_mind.analysis import conversations
from safe_mind.api import app_auth
from safe_mind.api.conversation_usage import estimated_cost
from safe_mind.core.config import settings
from safe_mind.main import app
from safe_mind.storage.conversations import ConversationQuotaExceeded, ConversationStore


def _scores(value):
    return dict.fromkeys(SCORE_KEYS, value)


def test_batch_submits_one_redacted_responses_request_per_whole_conversation(monkeypatch):
    client = Mock()
    client.files.create.return_value.id = "file-1"
    client.batches.create.return_value.id = "batch-1"
    monkeypatch.setattr(conversations, "conversation_client", lambda: client)
    store = Mock()
    job = {"_id": "job-1", "attempts": {"one": 1, "two": 1}}
    transcript = "Child: My email is kid@example.test.\nAssistant: How are you?"

    assert conversations.submit_batch(store, job, {"one": transcript, "two": "ילד: אני בסדר"})
    upload = client.files.create.call_args.kwargs
    lines = [json.loads(line) for line in upload["file"][1].splitlines()]
    assert len(lines) == 2
    assert lines[0]["body"]["input"] == transcript.replace("kid@example.test", "[EMAIL]")
    assert lines[0]["body"]["store"] is False
    assert lines[0]["body"]["model"] == "gpt-6-luna"
    assert upload["expires_after"]["seconds"] == 172800
    assert client.batches.create.call_args.kwargs["endpoint"] == "/v1/responses"
    store.mark_pending.assert_called_once()


def test_model_result_does_not_fill_missing_scores_with_defaults():
    body = {
        "status": "completed",
        "usage": {"input_tokens": 1000, "output_tokens": 100, "input_tokens_details": {"cached_tokens": 200}},
        "output": [{"type": "message", "content": [{"type": "output_text", "text": '{"risk": 3}'}]}],
    }
    scores, usage = conversations._result(body, "batch")
    assert scores is None
    assert estimated_cost(usage) == pytest.approx(0.000066)
    body["output"][0]["content"][0]["text"] = json.dumps(_scores(3))
    assert conversations._result(body, "batch")[0] == _scores(3)
    body["output"][0]["content"] = [{"type": "refusal", "refusal": "refused"}]
    assert conversations._result(body, "batch")[0] is None


def _message(*texts, phase=None):
    msg = {"type": "message", "content": [{"type": "output_text", "text": t} for t in texts]}
    if phase is not None:
        msg["phase"] = phase
    return msg


@pytest.mark.parametrize("mode", ["direct", "batch"])
def test_result_joins_score_fragments_and_prefers_final_answer(mode):
    raw = json.dumps(_scores(7))
    final = _message(raw[:9], raw[9:], phase="final_answer")
    body = {"status": "completed", "output": [
        {"type": "reasoning"}, _message("private", phase="commentary"), _message("other"), final,
    ]}
    assert conversations._result(body, mode) == (_scores(7), {"model": conversations.MODEL, "mode": mode})
    body["output"] = [_message(raw[:9]), _message(raw[9:])]
    assert conversations._result(body, mode)[0] == _scores(7)


@pytest.mark.parametrize(("output", "code"), [
    ([_message(json.dumps(_scores(i)), phase="final_answer") for i in (2, 9)], "multiple_final_answers"),
    ([_message(json.dumps(_scores(i))) for i in (2, 9)], "invalid_multipart_json"),
    ([_message(json.dumps(_scores(3)), phase="commentary")], "unexpected_output"),
    ([_message("private", None)], "invalid_content"),
    ([{**_message(json.dumps(_scores(2))), "status": "incomplete"}], "invalid_message"),
    ([_message('{"risk":', "3}")], "invalid_scores"),
    ([_message("", json.dumps(_scores(11)))], "invalid_scores"),
    ([{"type": "message", "content": [{"type": "refusal", "refusal": "private"}]},
      _message(json.dumps(_scores(3)), phase="final_answer")], "refusal"),
])
def test_result_rejects_ambiguous_or_invalid_scores_without_saving_content(output, code):
    scores, usage = conversations._result({"status": "completed", "output": output}, "batch")
    assert scores is None
    assert usage["failure_code"] == code
    assert "private" not in json.dumps(usage)


def test_batch_consumes_partial_results_by_id_then_queues_file_deletion():
    job = {"_id": "job", "status": "pending", "batch_id": "batch", "file_id": "input",
           "attempts": {"one": 1, "two": 1}, "mode": "batch"}
    client = Mock()
    client.batches.retrieve.return_value = SimpleNamespace(
        status="expired", output_file_id="output", error_file_id=None,
    )
    row = {"custom_id": "two", "response": {"status_code": 200, "body": {
        "status": "completed", "output": [
            {"type": "message", "content": [{"type": "output_text", "text": json.dumps(_scores(7))}]}
        ],
    }}}
    client.files.with_streaming_response.content.return_value = nullcontext(
        SimpleNamespace(iter_lines=lambda: [json.dumps(row)]),
    )
    store = Mock()
    conversations._poll_job(store, job, client, datetime.now(UTC))
    assert store.finish_event.call_args_list[0].args[:3] == (job, "two", _scores(7))
    assert store.jobs.update_one.call_args.args[1]["$set"]["files_to_delete"] == ["input", "output"]
    conversations._poll_job(
        store, {**job, "status": "cleanup", "files_to_delete": ["input", "output"]},
        client, datetime.now(UTC),
    )
    assert [call.args[0] for call in client.files.delete.call_args_list] == ["input", "output"]


def test_unknown_batch_submission_is_reconciled_without_creating_a_second_batch():
    now = datetime.now(UTC)
    job = {"_id": "job", "status": "creating", "created_at": now - timedelta(minutes=5)}
    client = Mock()
    client.batches.list.side_effect = [
        [], [SimpleNamespace(id="batch", metadata={"safemind_job": "job"})],
    ]
    store = Mock()
    conversations._poll_job(store, job, client, now)
    store.mark_pending.assert_not_called()
    conversations._poll_job(store, job, client, now + timedelta(minutes=5))
    store.mark_pending.assert_called_once_with(job, "batch")
    client.batches.create.assert_not_called()


@pytest.mark.parametrize(("stage", "job_status"), [("batch_upload", "uploading"), ("batch_create", "uploaded")])
def test_batch_submission_rejection_persists_stage_before_cleanup(monkeypatch, stage, job_status):
    from httpx import Request, Response

    store = Mock()
    client = Mock()
    error = BadRequestError(
        "private provider message",
        response=Response(400, request=Request("POST", "https://example.test")),
        body={"code": "billing_hard_limit_reached"},
    )
    job = {"_id": "job", "status": job_status, "attempts": {"one": 1}, "mode": "batch", "file_id": "file"}
    if job_status == "uploading":
        client.files.create.side_effect = error
        monkeypatch.setattr(conversations, "conversation_client", lambda: client)
        assert not conversations.submit_batch(store, job, {"one": "Synthetic"})
    else:
        client.batches.create.side_effect = error
        assert not conversations._create_batch(store, job, client)
    store.finish_event.assert_called_once_with(job, "one", None, {
        "model": conversations.MODEL, "mode": "batch", "failure_stage": stage,
        "failure_code": "billing_hard_limit_reached", "http_status": 400,
    })


def test_polling_interrupted_result_stream_does_not_queue_cleanup(monkeypatch):
    store = Mock()
    client = Mock()
    job = {"_id": "job", "status": "pending", "batch_id": "batch", "file_id": "input",
           "attempts": {"one": 1}, "mode": "batch"}
    store.jobs.find_one_and_update.side_effect = [job, None]
    client.batches.retrieve.return_value = SimpleNamespace(status="completed", output_file_id="out", error_file_id=None)

    def interrupted():
        yield json.dumps({"custom_id": "one", "response": {"status_code": 429,
                          "body": {"error": {"code": "rate_limit_exceeded", "message": "private"}}}})
        raise ReadTimeout("private transport details")

    client.files.with_streaming_response.content.return_value = nullcontext(SimpleNamespace(iter_lines=interrupted))
    monkeypatch.setattr(conversations, "conversation_client", lambda: client)
    assert conversations.poll_conversation_jobs(store, datetime.now(UTC)) == {"polled": 1, "poll_errors": 1}
    usage = store.finish_event.call_args.args[-1]
    assert usage["failure_stage"] == "provider_request" and usage["failure_code"] == "rate_limit_exceeded"
    assert usage["http_status"] == 429
    store.jobs.update_one.assert_not_called()


def test_daily_finalizer_waits_for_complete_input_then_weights_each_conversation_equally():
    store = Mock()
    user_id = str(uuid4())
    day = "2026-10-09"
    candidate = {"_id": f"{user_id}:{day}", "day": day, "user_id": user_id, "revision": 2}
    store.days.find.return_value.sort.side_effect = [[candidate], [candidate], []]
    store.events.find.side_effect = [
        [{"status": "completed", "scores": _scores(3)}, {"status": "pending"}],
        [{"status": "completed", "scores": _scores(3)}, {"status": "completed", "scores": _scores(7)}],
    ]
    now = datetime(2026, 10, 10, 0, 5, tzinfo=UTC)
    assert finalize_conversation_days(store, now)["waiting"] == 1
    store.days.replace_one.assert_not_called()
    assert finalize_conversation_days(store, now + timedelta(minutes=5))["finalized"] == 1
    snapshot = store.days.replace_one.call_args.args[1]
    assert snapshot["scores"] == _scores(5)
    assert snapshot["decision"]["reason"] == "insufficient_baseline"
    assert "delivery" not in snapshot


@pytest.mark.parametrize(("scored", "total", "status"), [(9, 10, "finalized"), (2, 3, "finalized"), (1, 2, "incomplete")])
def test_coverage_closes_terminal_days_at_cutoff(scored, total, status):
    store = Mock()
    user_id = str(uuid4())
    day = "2026-10-09"
    candidate = {"_id": f"{user_id}:{day}", "day": day, "user_id": user_id, "revision": 2}
    store.days.find.return_value.sort.side_effect = [[candidate], []]
    store.events.find.return_value = (
        [{"status": "completed", "scores": _scores(4)}] * scored + [{"status": "failed"}] * (total - scored)
    )
    now = datetime(2026, 10, 10, 0, 5, tzinfo=UTC)
    assert finalize_conversation_days(store, now, coverage_enabled=True)[status] == 1
    snapshot = store.days.replace_one.call_args.args[1]
    assert snapshot["coverage"] == {"eligible": total, "scored": scored, "missing": {"processing_failed": total - scored}}
    assert snapshot["scores"] == _scores(4)
    assert ("decision" in snapshot) == (status == "finalized")


@pytest.mark.parametrize(("body", "stage", "code"), [
    ({"status": "incomplete", "incomplete_details": {"reason": "max_output_tokens"}}, "model_response", "max_output_tokens"),
    ({"status": "completed", "output": [{"type": "message", "content": [{"type": "refusal", "refusal": "private"}]}]},
     "model_response", "refusal"),
    ({"status": "completed", "output": [{"type": "message", "content": [{"type": "output_text", "text": "{\"risk\":1}"}]}]},
     "score_validation", "invalid_scores"),
    ({"status": "failed", "error": {"code": "unrecognized_private_value"}}, "provider_request", "response_failed"),
    ({"status": "completed", "output": [None]}, "result_import", "unexpected_output"),
])
def test_score_attempt_records_only_sanitized_failures(body, stage, code):
    scores, usage = conversations._result({**body, "usage": {"input_tokens": 200, "output_tokens": 50}}, "batch")
    assert scores is None
    assert usage == {"model": conversations.MODEL, "mode": "batch", "input_tokens": 200, "output_tokens": 50,
                     "cached_input_tokens": 0, "failure_stage": stage, "failure_code": code}


@pytest.mark.parametrize("accepted", [True, False])
def test_conversation_worker_sends_only_when_enabled_and_claims_once(monkeypatch, accepted):
    user_id = uuid4()
    store = Mock()
    store.days.find_one_and_update.side_effect = [{
        "_id": "day", "decision": {
            "child_user_id": user_id, "target_day": "2026-10-10", "should_send_push": True,
            "reason": "gate_met", "gate_window_days": 3, "required_deviation_days": 3,
        },
    }, None, None]
    store.days.update_many.return_value.modified_count = 0
    signals = Mock()
    signals.get_app_user_by_child_user_id.return_value = SimpleNamespace(
        child_user_id=user_id, parent_phone="+972000000000",
    )
    send = Mock(return_value=SimpleNamespace(sent=accepted, message_id="test" if accepted else None))
    monkeypatch.setattr("safe_mind.alerts.conversation_days.send_parent_whatsapp_alert", send)
    store.jobs.find_one.return_value = None
    monkeypatch.setattr(lambda_conversations, "get_conversation_store", lambda: store)
    monkeypatch.setattr(lambda_conversations, "get_signal_store", lambda: signals)
    monkeypatch.setattr(lambda_conversations, "poll_conversation_jobs", Mock(return_value={"imported": 0}))
    monkeypatch.setattr(lambda_conversations, "finalize_conversation_days", Mock(return_value={"finalized": 1}))
    monkeypatch.setattr(settings, "eval_auto_delivery", False)

    disabled = lambda_conversations.handler({"send_alerts": False}, None)
    assert disabled == {"imported": 0, "finalized": 1, "oldest_job_seconds": 0}
    store.days.find_one_and_update.assert_not_called()
    send.assert_not_called()

    enabled = lambda_conversations.handler({"send_alerts": True}, None)
    assert enabled["whatsapp_sent"] == int(accepted)
    assert enabled["whatsapp_review"] == int(not accepted)
    repeat = lambda_conversations.handler({"send_alerts": True}, None)
    assert repeat["whatsapp_sent"] == repeat["whatsapp_review"] == 0
    send.assert_called_once()
    assert store.days.update_one.call_args.args[1]["$set"] == {
        "delivery": "sent" if accepted else "review",
        "delivery_message_id": "test" if accepted else None,
    }


def test_app_api_preserves_pending_ack_and_never_echoes_invalid_transcript(monkeypatch):
    user = SimpleNamespace(child_user_id=uuid4(), external_device_id="device", token_hash="a" * 64)
    event_id = str(uuid4())
    store = Mock()
    store.reserve.return_value = {"attempts": {event_id: 1}}
    store.get_events.return_value = {event_id: {"status": "pending"}}
    monkeypatch.setattr(settings, "conversation_mode", "batch")
    monkeypatch.setattr(app_auth, "get_conversation_store", lambda: store)
    submit = Mock()
    monkeypatch.setattr(app_auth, "submit_batch", submit)
    monkeypatch.setitem(app.dependency_overrides, app_auth.require_app_user, lambda: user)
    client = TestClient(app)
    payload = {"deviceId": "device", "messages": [
        {"eventId": event_id, "occurredAt": "2026-10-09T11:00:00Z", "text": "שיחה מלאה"},
    ]}
    response = client.post("/v1/app/messages", json=payload)
    assert response.status_code == 202
    assert response.json()["events"][0]["storedSignal"]["stored"] is False
    assert submit.call_args.args[2] == {event_id: "שיחה מלאה"}
    store.reserve.side_effect = ConversationQuotaExceeded(0, datetime.now(UTC) + timedelta(hours=1))
    rejected = client.post("/v1/app/messages", json=payload)
    assert rejected.status_code == 429
    assert rejected.json()["detail"]["remaining"] == 0
    assert int(rejected.headers["Retry-After"]) > 0
    assert submit.call_count == 1
    payload["messages"][0]["text"] = "PRIVATE_TRANSCRIPT" * 1000
    invalid = client.post("/v1/app/messages", json=payload)
    assert invalid.status_code == 422
    assert "PRIVATE_TRANSCRIPT" not in invalid.text


@pytest.mark.skipif(not os.getenv("SAFE_MIND_TEST_MONGO_URI"), reason="requires a MongoDB replica set")
def test_real_mongodb_serializes_quota_and_deduplicates_retries():
    from pymongo import MongoClient

    from safe_mind.storage.mongo_store import MongoSignalStore

    uri = os.environ["SAFE_MIND_TEST_MONGO_URI"]
    name = f"sm_conversation_test_{uuid4().hex[:12]}"
    with MongoClient(uri) as client:
        try:
            legacy = MongoSignalStore(uri, name)
            legacy.initialize()
            store = ConversationStore(client[name])
            now = datetime.now(UTC)
            user_id = str(uuid4())
            duplicate = str(uuid4())
            ids = [duplicate, duplicate, *(str(uuid4()) for _ in range(7))]

            def reserve(event_id):
                try:
                    return store.reserve(user_id, {event_id: now}, "batch", now, 3)
                except ConversationQuotaExceeded:
                    return None

            with ThreadPoolExecutor(max_workers=5) as workers:
                jobs = list(workers.map(reserve, ids))
            assert sum(job is not None for job in jobs) == 3
            assert store.events.count_documents({"user_id": user_id}) == 3
            assert store.quotas.find_one({"_id": f"{user_id}:{now.date()}"})["used"] == 3
            row = store.events.find_one({"user_id": user_id})
            assert reserve(row["event_id"]) is None
            assert "text" not in row
        finally:
            client.drop_database(name)
