import re
from datetime import UTC, datetime
from uuid import UUID, uuid4

from pymongo.errors import DuplicateKeyError

from safe_mind.storage.models import AppUser
from safe_mind.storage.mongo_store import MongoSignalStore

ACTIVE_TOKEN = {"$regex": "^[0-9a-f]{64}$"}


def normalize_access_phone(value: str | None) -> str | None:
    if value is None:
        return None
    phone = re.sub(r"[\s().-]", "", value)
    if re.fullmatch(r"0[2-9][0-9]{7,8}", phone):
        phone = "+972" + phone[1:]
    elif phone.startswith("00"):
        phone = "+" + phone[2:]
    elif phone.startswith("972"):
        phone = "+" + phone
    return phone if re.fullmatch(r"\+[1-9][0-9]{7,14}", phone) else None


class AppAccessStore:
    def __init__(self, store: MongoSignalStore):
        self.store = store
        self.db = store.conversation_database()

    def approval(self, phone: str | None, *, session=None) -> str | None:
        if phone is None:
            return None
        row = self.db.app_phone_allowlist.find_one({"_id": phone}, {"approval_id": 1}, session=session)
        return row["approval_id"] if row else None

    def overview(self) -> dict:
        phones = [
            row["_id"] for row in self.db.app_phone_allowlist.find({}, {"_id": 1}).sort("_id", 1)
        ]
        return {
            "phones": phones,
            "affectedDevices": self.db.app_users.count_documents({
                "parent_phone": {"$in": self._unapproved_aliases(set(phones))},
                "token_hash": ACTIVE_TOKEN,
            }),
        }

    def existing_identity(
        self, phone: str, device_id: str, legacy_phone: str,
    ) -> tuple[UUID, UUID, str] | None:
        rows = self.db.app_users.find(
            {"external_device_id": device_id},
            {"parent_phone": 1, "child_user_id": 1, "device_id": 1},
        ).sort([("created_at", 1), ("_id", 1)])
        first_match = None
        for row in rows:
            if normalize_access_phone(row["parent_phone"]) == phone:
                identity = UUID(row["child_user_id"]), UUID(row["device_id"]), row["parent_phone"]
                if row["parent_phone"] == legacy_phone:
                    return identity
                if first_match is None:
                    first_match = identity
        return first_match

    def add(self, phone: str, parent_name: str | None = None, *, replace_name: bool = True) -> bool:
        approval_id = uuid4().hex

        def add(session):
            update = {"$setOnInsert": {"approval_id": approval_id}}
            if parent_name is not None and replace_name:
                update["$set"] = {"parent_name": parent_name}
            elif parent_name is not None:
                update["$setOnInsert"]["parent_name"] = parent_name
            result = self.db.app_phone_allowlist.update_one(
                {"_id": phone}, update, upsert=True, session=session,
            )
            return result.upserted_id is not None

        return self._transaction(add)

    def remove(self, phone: str, *, approval_id: str | None = None) -> int:
        def remove(session):
            filters = {"_id": phone}
            if approval_id is not None:
                filters["approval_id"] = approval_id
            removed = self.db.app_phone_allowlist.delete_one(filters, session=session)
            if not removed.deleted_count:
                return 0
            aliases = [
                raw for raw in self.db.app_users.distinct("parent_phone", session=session)
                if normalize_access_phone(raw) == phone
            ]
            return self._revoke(aliases, session)

        return self._transaction(remove)

    def revoke_unapproved(self) -> int:
        def reconcile(session):
            approved = set(self.db.app_phone_allowlist.distinct("_id", session=session))
            return self._revoke(self._unapproved_aliases(approved, session=session), session)

        return self._transaction(reconcile)

    def create_challenge(self, phone: str, approval: str, **challenge) -> bool:
        # OTP delivery happens outside MongoDB and may overlap a profile purge.
        def create(session):
            if self.approval(phone, session=session) != approval:
                return False
            self.store.create_login_challenge(**challenge, access_approval=approval, session=session)
            return True

        return self._transaction(create)

    def purge(self, phone: str, approval_id: str) -> dict | None:
        def purge_profile(session):
            removed = self.db.app_phone_allowlist.delete_one(
                {"_id": phone, "approval_id": approval_id}, session=session,
            )
            if not removed.deleted_count:
                return None

            def matching_phones(collection):
                return [raw for raw in collection.distinct("parent_phone", session=session)
                        if normalize_access_phone(raw) == phone]

            users = self.db.app_users
            challenges = self.db.app_login_challenges
            ids = users.distinct("child_user_id", {
                "parent_phone": {"$in": matching_phones(users)},
            }, session=session)
            child = {"child_user_id": {"$in": ids}}
            challenges.delete_many({"$or": [
                child, {"parent_phone": {"$in": matching_phones(challenges)}},
                {"access_approval": approval_id},
            ]}, session=session)
            for collection in (self.db.message_events, self.db.daily_signal_scores,
                               self.db.parent_alert_decisions, self.db.user_baselines,
                               self.db.next_integration_mappings, users):
                collection.delete_many(child, session=session)

            owned = {"user_id": {"$in": ids}, "scope": {"$ne": "eval"}}
            self.db.conversation_days.delete_many(owned, session=session)
            self.db.conversation_events.delete_many(owned, session=session)
            for uid in ids:
                # These collections encode the UUID and a colon in the primary key.
                prefix = {"_id": {"$regex": "^" + re.escape(uid + ":")}}
                self.db.conversation_android_messages.delete_many(prefix, session=session)
                self.db.conversation_quotas.delete_many(prefix, session=session)

            jobs = self.db.conversation_jobs
            jobs.delete_many({**owned, "status": {"$in": ["done", "direct"]}}, session=session)
            # Retain only random provider lookup keys until the worker deletes the files.
            pending = 0
            for job in jobs.find(owned, session=session):
                cleanup = {key: job[key] for key in (
                    "_id", "created_at", "batch_id", "file_id", "files_to_delete",
                ) if key in job}
                cleanup.update(status="purging", previous_status=job["status"], next_check_at=datetime.now(UTC))
                jobs.replace_one({"_id": job["_id"]}, cleanup, session=session)
                pending += 1
            return {"deleted_devices": len(ids), "pending_cleanup": pending}

        return self._transaction(purge_profile)

    def verify(self, phone: str | None, *, token_hash: str, **challenge) -> tuple[bool, AppUser | None]:
        def verify(session):
            approval = self.approval(phone, session=session)
            if approval is None:
                return False, None
            pending = self.store.consume_login_challenge(
                **challenge, access_approval=approval, session=session,
            )
            if pending is None:
                return True, None
            return True, self.store.upsert_app_user(
                child_user_id=pending.child_user_id, device_id=pending.device_id,
                external_device_id=pending.external_device_id, name=pending.name,
                parent_phone=pending.parent_phone, token_hash=token_hash, session=session,
            )

        return self._transaction(verify)

    def _unapproved_aliases(self, approved: set[str], *, session=None) -> list[str | None]:
        return [
            raw for raw in self.db.app_users.distinct("parent_phone", session=session)
            if normalize_access_phone(raw) not in approved
        ]

    def _revoke(self, aliases: list[str | None], session) -> int:
        if not aliases:
            return 0
        return self.db.app_users.update_many(
            {"parent_phone": {"$in": aliases}, "token_hash": ACTIVE_TOKEN},
            [
                {"$set": {
                    # A per-user marker preserves the unique index and cannot match a SHA-256 token hash.
                    "token_hash": {"$concat": ["revoked:", "$child_user_id"]},
                    "previous_app_ping_at": {"$ifNull": ["$last_app_ping_at", "$previous_app_ping_at"]},
                    "updated_at": datetime.now(UTC),
                }},
                {"$unset": [
                    "last_app_ping_at", "app_ping_alert_status", "app_ping_alert_at",
                    "app_ping_alert_message_id",
                ]},
            ],
            session=session,
        ).modified_count

    def _transaction(self, operation):
        # Serialize approvals, verification and revocations, including an absent approval.
        lock = self.db.app_phone_access_state
        try:
            lock.update_one({"_id": "membership"}, {"$setOnInsert": {"revision": 0}}, upsert=True)
        except DuplicateKeyError:
            pass

        def transaction(session):
            lock.update_one({"_id": "membership"}, {"$inc": {"revision": 1}}, session=session)
            return operation(session)

        with self.db.client.start_session() as session:
            return session.with_transaction(transaction)
