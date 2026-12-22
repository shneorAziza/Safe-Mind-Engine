from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from uuid import uuid4

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from safe_mind.analysis.android_transcripts import CapturedTurn, group_turns, rebuild_unit
from safe_mind.core.config import settings
from safe_mind.storage.factory import get_signal_store
from safe_mind.storage.mongo_store import MongoSignalStore


class ConversationQuotaExceeded(Exception):
    def __init__(self, remaining: int, reset_at: datetime):
        self.remaining = remaining
        self.reset_at = reset_at


class AppSessionExpired(Exception):
    pass


def alert_cutoff(day: date) -> datetime:
    return datetime.combine(day + timedelta(days=1), time(0, 5), tzinfo=UTC)


class ConversationStore:
    def __init__(self, db: Any):
        self.db = db
        self.events = db.conversation_events
        self.jobs = db.conversation_jobs
        self.days = db.conversation_days
        self.quotas = db.conversation_quotas
        self.android_messages = db.conversation_android_messages
        self.eval_runs = db.conversation_eval_runs

    def eval_events(self, run_id: str) -> list[dict]:
        return list(self.events.find(
            {"user_id": run_id, "scope": "eval"}, {"input_digest": 0},
        ).sort("sequence", 1))

    def reserve(
        self, user_id: str, items: dict[str, datetime], mode: str, now: datetime, limit: int,
        *, token_hash: str | None = None,
    ) -> dict | None:
        """Atomically reserve all new events in the request and claim eligible retries."""
        def reserve_transaction(session, quota_id, remaining):
            existing = self.get_events(user_id, list(items), session=session)
            new = {key: {"occurred_at": dt} for key, dt in items.items() if key not in existing}
            if len(new) > remaining:
                reset_day = now.date() + timedelta(days=1)
                reset = datetime.combine(reset_day, datetime.min.time(), tzinfo=UTC)
                raise ConversationQuotaExceeded(remaining, reset)
            retry = [
                key for key, event in existing.items()
                if event["status"] == "failed" and event["attempt"] == 1
            ]
            return self._save_reservation(session, quota_id, user_id, new, retry, mode, now)

        return self._with_quota(user_id, now, limit, reserve_transaction, token_hash)

    def reserve_android(
        self, user_id: str, turns: dict[str, CapturedTurn], mode: str,
        now: datetime, limit: int, budget: int,
        *, token_hash: str | None = None,
    ) -> tuple[dict | None, dict[str, list[str]], dict[str, str]]:
        def reserve_transaction(session, quota_id, remaining):
            assignments = {
                row["message_id"]: row["event_ids"] for row in self.android_messages.find(
                    {"_id": {"$in": [f"{user_id}:{key}" for key in turns]}}, session=session,
                )
            }
            known_ids = list(dict.fromkeys(key for ids in assignments.values() for key in ids))
            existing = self.get_events(user_id, known_ids, session=session)
            transcripts = {}
            retry = []
            for key, event in existing.items():
                if event["status"] == "submitting" or (
                    event["status"] == "failed" and event["attempt"] == 1
                ):
                    transcript = rebuild_unit(key, event["members"], turns, budget)
                    if transcript is not None:
                        transcripts[key] = transcript
                        if event["status"] == "failed":
                            retry.append(key)

            fresh = {key: turn for key, turn in turns.items() if key not in assignments}
            new = {}
            new_assignments: dict[str, list[str]] = {key: [] for key in fresh}
            for index, unit in enumerate(group_turns(fresh, budget)):
                key = unit.event_id
                row = {"occurred_at": unit.occurred_at, "members": unit.members}
                if index < remaining:
                    transcripts[key] = unit.transcript
                else:
                    row.update(status="skipped", reason="daily_conversation_limit")
                new[key] = row
                for member in unit.members:
                    new_assignments[member["id"]].append(key)
            if new_assignments:
                self.android_messages.insert_many([
                    {"_id": f"{user_id}:{key}", "message_id": key, "event_ids": event_ids}
                    for key, event_ids in new_assignments.items()
                ], session=session)
            job = self._save_reservation(
                session, quota_id, user_id, new, retry, mode, now, android=True,
            )
            return job, {**assignments, **new_assignments}, transcripts

        return self._with_quota(user_id, now, limit, reserve_transaction, token_hash)

    def _with_quota(self, user_id, now, limit, reserve, token_hash):
        quota_id = f"{user_id}:{now.date()}"

        def reserve_transaction(session):
            # Serialize app reservations with purge, including a first request after midnight.
            if token_hash is not None:
                locked = self.db.app_users.update_one(
                    {"child_user_id": user_id, "token_hash": token_hash},
                    {"$inc": {"reservation_revision": 1}}, session=session,
                )
                if not locked.matched_count:
                    raise AppSessionExpired()
            quota = self.quotas.find_one_and_update(
                {"_id": quota_id}, {"$inc": {"revision": 1}, "$setOnInsert": {"used": 0}},
                upsert=True, return_document=ReturnDocument.AFTER, session=session,
            )
            return reserve(session, quota_id, max(0, limit - quota["used"]))

        # Reservations across UTC midnight can race on days or message assignments.
        with self.db.client.start_session() as session:
            for attempt in range(3):
                try:
                    return session.with_transaction(reserve_transaction)
                except DuplicateKeyError:
                    if attempt == 2:
                        raise

    def _save_reservation(self, session, quota_id, user_id, new, retry, mode, now, *, android=False):
        job_id = uuid4().hex
        eligible_days = set()
        for occurred_day in sorted({row["occurred_at"].date() for row in new.values()}):
            if now >= alert_cutoff(occurred_day):
                continue
            day = occurred_day.isoformat()
            day_filter = {"_id": f"{user_id}:{day}"}
            previous = self.days.find_one(day_filter, {"status": 1}, session=session)
            if previous and previous["status"] != "open":
                continue
            day_row = self.days.find_one_and_update(
                day_filter,
                {
                    "$setOnInsert": {"user_id": user_id, "day": day, "status": "open"},
                    "$inc": {"revision": 1},
                },
                upsert=True, session=session, return_document=ReturnDocument.AFTER,
            )
            if day_row["status"] == "open":
                eligible_days.add(day)

        charged = {key: 1 for key, row in new.items() if row.get("status") != "skipped"}
        if new:
            events = []
            for key, row in new.items():
                day = row["occurred_at"].date().isoformat()
                provider_fields = {"status": "submitting", "attempt": 1, "job_id": job_id}
                events.append({
                    "_id": f"{user_id}:{key}", "user_id": user_id, "event_id": key,
                    "day": day, "received_at": now, "alert_eligible": day in eligible_days,
                    **(provider_fields if key in charged else {}), **row,
                })
            self.events.insert_many(events, session=session)
        if retry:
            retry_filter = {"_id": {"$in": [f"{user_id}:{key}" for key in retry]}}
            retry_days = self.events.distinct("day", {**retry_filter, "alert_eligible": True}, session=session)
            self.days.update_many(
                {"user_id": user_id, "day": {"$in": retry_days}, "status": "open"},
                {"$inc": {"revision": 1}}, session=session,
            )
            self.events.update_many(
                retry_filter,
                {"$set": {"status": "submitting", "attempt": 2, "job_id": job_id}},
                session=session,
            )
        if charged:
            self.quotas.update_one({"_id": quota_id}, {"$inc": {"used": len(charged)}}, session=session)
        if not charged and not retry:
            return None
        job = {
            "_id": job_id, "user_id": user_id, "attempts": {**charged, **dict.fromkeys(retry, 2)},
            "status": "uploading" if mode == "batch" else "direct",
            "mode": mode, "created_at": now, "next_check_at": now + timedelta(minutes=2),
        }
        if android:
            job["android"] = True
        self.jobs.insert_one(job, session=session)
        return job

    def get_events(self, user_id: str, event_ids: list[str], *, session=None) -> dict[str, dict]:
        return {
            event["event_id"]: event for event in self.events.find(
                {"_id": {"$in": [f"{user_id}:{event_id}" for event_id in event_ids]},
                 "scope": {"$ne": "eval"}},
                session=session,
            )
        }

    def finish_event(
        self, job: dict, event_id: str, scores: dict | None, usage: dict,
    ) -> None:
        attempt = job["attempts"][event_id]
        def finish(session):
            event = self.events.find_one_and_update({
                "_id": f"{job['user_id']}:{event_id}", "job_id": job["_id"],
                "status": {"$in": ["submitting", "pending"]},
            },
            {"$set": {
                "status": "completed" if scores is not None else "failed",
                "scores": scores, f"usage.attempt_{attempt}": usage,
            }}, projection={"day": 1, "alert_eligible": 1}, session=session)
            if event and event.get("alert_eligible"):
                self.days.update_one(
                    {"_id": f"{job['user_id']}:{event['day']}", "status": "open"},
                    {"$inc": {"revision": 1}}, session=session,
                )

        with self.db.client.start_session() as session:
            session.with_transaction(finish)

    def mark_pending(self, job: dict, batch_id: str) -> None:
        # Persist the provider reference first so a crash cannot lose an accepted batch.
        self.jobs.update_one(
            {"_id": job["_id"], "status": "creating"},
            {"$set": {"status": "pending", "batch_id": batch_id}},
        )
        self.events.update_many(
            {"job_id": job["_id"], "status": "submitting"}, {"$set": {"status": "pending"}},
        )


def get_conversation_store() -> ConversationStore:
    if settings.signal_store_provider != "mongodb":
        raise RuntimeError("Conversation processing requires MongoDB.")
    store = get_signal_store()
    if not isinstance(store, MongoSignalStore):
        raise RuntimeError("Conversation processing requires MongoDB.")
    store.initialize()
    return ConversationStore(store.conversation_database())
