import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pymongo import MongoClient

from safe_mind.api import app_access, app_auth
from safe_mind.core.config import settings, validate_production_settings
from safe_mind.integrations.sms_verification import VerificationCodeSendResult
from safe_mind.main import app
from safe_mind.storage.mongo_store import MongoSignalStore

ACCESS = "/eval/app-access"
ADMIN = ("eval-test", "synthetic-admin-password")
APPROVED = "+972501234567"
LOCAL = "0501234567"
OTHER = "+972509876543"


@pytest.fixture
def access_setup(monkeypatch):
    uri = os.getenv("SAFE_MIND_TEST_MONGO_URI")
    if not uri:
        pytest.skip("requires a MongoDB replica set")
    name = "sm_app_access_test_" + uuid4().hex
    store = MongoSignalStore(uri, name)
    monkeypatch.setattr(app_access, "get_signal_store", lambda: store)
    monkeypatch.setattr(app_auth, "get_signal_store", lambda: store)
    monkeypatch.setattr(settings, "signal_store_provider", "mongodb")
    monkeypatch.setattr(settings, "eval_auth_username", ADMIN[0])
    monkeypatch.setattr(settings, "eval_auth_password", ADMIN[1])
    monkeypatch.setattr(settings, "phone_allowlist_enabled", False)
    monkeypatch.setattr(settings, "conversation_mode", "direct")
    send = Mock(return_value=VerificationCodeSendResult(sent=True))
    monkeypatch.setattr(app_auth, "send_verification_code", send)
    ingest = Mock(side_effect=AssertionError("Revoked token must not reach scoring"))
    monkeypatch.setattr(app_auth, "_ingest_conversations", ingest)
    with MongoClient(uri, serverSelectionTimeoutMS=5000) as client:
        try:
            yield TestClient(app), client[name], send, ingest
        finally:
            client.drop_database(name)


def _start(http, device, phone):
    return http.post("/v1/auth/start", json={"deviceId": device, "phoneNumber": phone, "name": "Test"})


def _challenge(http, send, device, phone):
    response = _start(http, device, phone)
    assert response.status_code == 200
    return {"challengeId": response.json()["challengeId"], "code": send.call_args.kwargs["code"]}


def _verify(http, challenge, phone):
    return http.post("/v1/auth/verify", json={**challenge, "phoneNumber": phone})


def _login(http, send, device, phone):
    response = _verify(http, _challenge(http, send, device, phone), phone)
    assert response.status_code == 200
    return response.json()


def _bearer(user):
    return {"Authorization": "Bearer " + user["token"]}


def _admin_phone(http, path, phone):
    return http.post(path, auth=ADMIN, json={"phone": phone})


def test_access_api_requires_basic_auth_and_json_before_mutation(access_setup, monkeypatch):
    http, _, _, _ = access_setup
    assert http.get(ACCESS).status_code == 401
    assert http.post(ACCESS, json={"phone": LOCAL}).status_code == 401
    assert http.post(ACCESS + "/reconcile", auth=ADMIN, content="").status_code == 415
    secret_input = "sensitive-synthetic-value" * 5
    malformed = _admin_phone(http, ACCESS, secret_input)
    assert malformed.status_code == 422 and secret_input not in malformed.text
    assert _admin_phone(http, ACCESS, "not a phone").status_code == 422
    assert _admin_phone(http, ACCESS, "050-123-4567").status_code == 200
    assert _admin_phone(http, ACCESS, APPROVED).status_code == 200
    response = http.get(ACCESS, auth=ADMIN)
    assert response.json() == {"enabled": False, "phones": [APPROVED], "affectedDevices": 0}
    assert response.headers["cache-control"] == "no-store"
    monkeypatch.setattr(settings, "eval_auth_password", None)
    monkeypatch.setattr(settings, "signal_store_provider", "sqlite")
    assert http.get(ACCESS).status_code == 503


def test_manual_rollout_blocks_existing_tokens_and_reconciles(access_setup, monkeypatch):
    http, db, send, ingest = access_setup
    keep = _login(http, send, "keep-device", APPROVED)
    deny = _login(http, send, "deny-device", OTHER)
    assert _admin_phone(http, ACCESS, LOCAL).status_code == 200
    assert http.get(ACCESS, auth=ADMIN).json()["affectedDevices"] == 1
    assert http.post(ACCESS + "/reconcile", auth=ADMIN, json={}).status_code == 409
    monkeypatch.setattr(settings, "phone_allowlist_enabled", True)
    assert http.get("/v1/me", headers=_bearer(keep)).status_code == 200
    assert http.get("/v1/me", headers=_bearer(deny)).status_code == 401
    send.reset_mock()
    assert _start(http, "new-device", OTHER).status_code == 403
    send.assert_not_called()
    assert http.post(ACCESS + "/reconcile", auth=ADMIN, json={}).json() == {"revokedDevices": 1}
    assert http.post(ACCESS + "/reconcile", auth=ADMIN, json={}).json() == {"revokedDevices": 0}
    assert db.app_users.find_one({"child_user_id": deny["childUserId"]})["token_hash"].startswith("revoked:")
    monkeypatch.setattr(settings, "phone_allowlist_enabled", False)
    assert http.get("/v1/me", headers=_bearer(deny)).status_code == 401
    ingest.assert_not_called()


def test_remove_all_phone_aliases_and_reapprove_with_fresh_code(access_setup, monkeypatch):
    http, db, send, ingest = access_setup
    first = _login(http, send, "device-a", LOCAL)
    second = _login(http, send, "device-b", APPROVED)
    for user in (first, second):
        assert http.post("/v1/app/ping", headers=_bearer(user), json={
            "deviceId": user["externalDeviceId"],
        }).status_code == 204
    assert _admin_phone(http, ACCESS, LOCAL).status_code == 200
    monkeypatch.setattr(settings, "phone_allowlist_enabled", True)
    stale = _challenge(http, send, "device-a", APPROVED)
    assert _admin_phone(http, ACCESS + "/remove", LOCAL).json() == {"revokedDevices": 2}
    assert _verify(http, stale, APPROVED).status_code == 403
    for user in (first, second):
        assert http.post("/v1/app/messages", headers=_bearer(user), json={
            "deviceId": user["externalDeviceId"], "messages": [{"text": "test", "timestamp": 1234}],
        }).status_code == 401
        row = db.app_users.find_one({"child_user_id": user["childUserId"]})
        assert row["token_hash"].startswith("revoked:")
        assert "last_app_ping_at" not in row and "app_ping_alert_status" not in row
    ingest.assert_not_called()
    assert _admin_phone(http, ACCESS, APPROVED).status_code == 200
    assert _verify(http, stale, LOCAL).status_code == 400
    new_challenge = _challenge(http, send, "device-a", APPROVED)
    send.assert_called_with(phone_number=APPROVED, code=new_challenge["code"])
    renewed = _verify(http, new_challenge, LOCAL).json()
    assert renewed["childUserId"] == first["childUserId"] and renewed["deviceId"] == first["deviceId"]
    row = db.app_users.find_one({"child_user_id": renewed["childUserId"]})
    assert "last_app_ping_at" not in row
    assert http.post("/v1/app/ping", headers=_bearer(renewed), json={"deviceId": "device-a"}).status_code == 204
    assert db.app_users.find_one({"child_user_id": renewed["childUserId"]})["app_ping_alert_status"] == "ready"


def test_login_verification_racing_removal_never_leaves_an_active_token(access_setup, monkeypatch):
    http, db, send, _ = access_setup
    monkeypatch.setattr(settings, "phone_allowlist_enabled", True)
    assert _admin_phone(http, ACCESS, APPROVED).status_code == 200
    challenge = _challenge(http, send, "racing-device", APPROVED)
    barrier = Barrier(2, timeout=10)

    def verify():
        barrier.wait()
        return _verify(http, challenge, APPROVED)

    def remove():
        barrier.wait()
        return _admin_phone(http, ACCESS + "/remove", APPROVED)

    with ThreadPoolExecutor(max_workers=2) as pool:
        verification, revocation = pool.submit(verify), pool.submit(remove)
        verified, revoked = verification.result(timeout=15), revocation.result(timeout=15)
    assert revoked.status_code == 200
    assert verified.status_code in (200, 403)
    if verified.status_code == 200:
        user = verified.json()
        assert http.get("/v1/me", headers=_bearer(user)).status_code == 401
        assert db.app_users.find_one({"child_user_id": user["childUserId"]})[
            "token_hash"
        ].startswith("revoked:")
    assert db.app_users.count_documents({"external_device_id": "racing-device", "token_hash": {
        "$regex": "^[0-9a-f]{64}$",
    }}) == 0


def test_allowlist_enforcement_requires_mongo(monkeypatch):
    monkeypatch.setattr(settings, "env", "local")
    monkeypatch.setattr(settings, "signal_store_provider", "sqlite")
    monkeypatch.setattr(settings, "conversation_mode", "legacy")
    monkeypatch.setattr(settings, "phone_allowlist_enabled", True)
    with pytest.raises(RuntimeError, match="allowlist enforcement requires MongoDB"):
        validate_production_settings()
