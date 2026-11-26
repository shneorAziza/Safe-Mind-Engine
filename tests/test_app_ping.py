import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from safe_mind import lambda_app_ping
from safe_mind.api import app_auth
from safe_mind.integrations import whatsapp
from safe_mind.main import app
from safe_mind.storage.mongo_store import MongoSignalStore
from safe_mind.storage.vector_store import SQLiteVectorStore


def _register(store):
    return store.upsert_app_user(
        child_user_id=uuid4(),
        device_id=uuid4(),
        external_device_id="test-device",
        name="Synthetic user",
        parent_phone="+15550102030",
        token_hash=app_auth._hash_secret("test-token"),
    )


def test_ping_requires_the_registered_device_and_records_server_time(monkeypatch, tmp_path):
    store = SQLiteVectorStore(tmp_path / "signals.sqlite3")
    store.initialize()
    user = _register(store)
    monkeypatch.setattr(app_auth, "get_signal_store", lambda: store)
    client = TestClient(app)
    url = "/v1/app/ping"
    headers = {"Authorization": "Bearer test-token"}

    assert client.post(url, json={"deviceId": user.external_device_id}).status_code == 401
    assert client.post(url, headers=headers, json={"deviceId": "other"}).status_code == 403
    assert client.post(url, headers=headers, json={}).status_code == 422
    with store._connect() as connection:
        assert not connection.execute("select 1 from app_pings").fetchall()

    before = datetime.now(UTC) - timedelta(milliseconds=1)
    for _ in range(2):
        response = client.post(url, headers=headers, json={"deviceId": user.external_device_id})
        assert response.status_code == 204
        assert response.content == b""
    with store._connect() as connection:
        (row,) = connection.execute("select child_user_id, last_ping_at from app_pings").fetchall()
    assert row[0] == str(user.child_user_id)
    assert before <= datetime.fromisoformat(row[1]) <= datetime.now(UTC)


def test_worker_uses_offline_template_and_reviews_uncertain_sends(monkeypatch):
    store = Mock(spec=MongoSignalStore)
    accepted = {"parent_phone": "+15550102030"}
    uncertain = {"parent_phone": "+15550102031"}
    store.review_stale_app_offline_alerts.return_value = 1
    store.claim_app_offline_alert.side_effect = [accepted, uncertain, None]
    monkeypatch.setattr(lambda_app_ping, "get_signal_store", lambda: store)
    monkeypatch.setattr(lambda_app_ping.settings, "whatsapp_app_offline_template_name", "offline")
    monkeypatch.setattr(lambda_app_ping.settings, "whatsapp_template_name", "signal_alert")
    monkeypatch.setattr(lambda_app_ping.settings, "whatsapp_template_language", "he")
    monkeypatch.setattr(lambda_app_ping.settings, "whatsapp_access_token", "test")
    monkeypatch.setattr(lambda_app_ping.settings, "whatsapp_phone_number_id", "123")

    def fake_urlopen(request, *, timeout):
        payload = json.loads(request.data)
        assert payload["template"] == {"name": "offline", "language": {"code": "he"}}
        if payload["to"] == uncertain["parent_phone"]:
            raise TimeoutError
        assert payload["to"] == accepted["parent_phone"]
        response = Mock(status=200)
        response.read.return_value = b'{"messages":[{"id":"test-message"}]}'
        result = Mock()
        result.__enter__ = Mock(return_value=response)
        result.__exit__ = Mock(return_value=False)
        return result

    monkeypatch.setattr(whatsapp, "urlopen", fake_urlopen)
    before = datetime.now(UTC)
    assert lambda_app_ping.handler({}, None) == {"accepted": 1, "review": 2}
    cutoff = store.claim_app_offline_alert.call_args.args[0]
    assert before <= cutoff + timedelta(hours=24) <= datetime.now(UTC)
    assert [call.args for call in store.finish_app_offline_alert.call_args_list] == [
        (accepted, "test-message"), (uncertain, None),
    ]


@pytest.mark.skipif(not os.getenv("SAFE_MIND_TEST_MONGO_URI"), reason="requires MongoDB")
def test_mongo_claim_is_atomic_and_recovery_rearms_the_alert():
    from pymongo import MongoClient

    uri = os.environ["SAFE_MIND_TEST_MONGO_URI"]
    name = f"sm_app_ping_test_{uuid4().hex[:12]}"
    store = MongoSignalStore(uri, name)
    now = datetime.now(UTC)
    cutoff = now - timedelta(hours=24)
    with MongoClient(uri) as client:
        try:
            store.initialize()
            user = _register(store)
            users = client[name].app_users
            identity = {"child_user_id": str(user.child_user_id)}
            assert store.claim_app_offline_alert(cutoff) is None
            assert store.record_app_ping(user.token_hash)
            assert store.claim_app_offline_alert(cutoff) is None
            users.update_one(identity, {"$set": {"last_app_ping_at": cutoff}})
            with ThreadPoolExecutor(max_workers=4) as workers:
                claims = list(workers.map(store.claim_app_offline_alert, [cutoff] * 4))
            (claim,) = [claim for claim in claims if claim is not None]
            store.finish_app_offline_alert(claim, "test-message")
            assert users.find_one(identity)["app_ping_alert_status"] == "accepted"
            assert store.claim_app_offline_alert(cutoff) is None
            assert store.record_app_ping(user.token_hash)
            users.update_one(identity, {"$set": {"last_app_ping_at": cutoff}})
            new_claim = store.claim_app_offline_alert(cutoff)
            assert new_claim is not None
            assert store.record_app_ping(user.token_hash)
            store.finish_app_offline_alert(new_claim, "old-message")
            row = users.find_one(identity)
            assert row["app_ping_alert_status"] == "ready"
            assert "app_ping_alert_message_id" not in row
            assert store.claim_app_offline_alert(cutoff) is None
        finally:
            client.drop_database(name)
