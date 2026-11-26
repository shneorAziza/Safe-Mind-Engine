import csv
import hashlib
import json
from datetime import UTC, date, datetime, timedelta
from io import StringIO
from typing import Literal
from uuid import UUID, uuid4, uuid5

from fastapi import HTTPException
from pydantic import BaseModel, Field

from safe_mind.alerts.conversation_days import daily_record_from_snapshot, mean_scores
from safe_mind.alerts.engine import rebuild_daily_alert_state
from safe_mind.alerts.models import AlertPolicy, ParentAlertDecision
from safe_mind.analysis.conversations import run_direct, submit_batch
from safe_mind.api.conversation_usage import day_views, event_view, summarize_usage
from safe_mind.integrations.parent_contacts import ParentContact
from safe_mind.integrations.whatsapp import send_parent_whatsapp_alert
from safe_mind.storage.conversations import ConversationStore

DIRECT_GROUP_SIZE = 8
MAX_CONVERSATIONS = 100


class DatasetInput(BaseModel):
    format: Literal["csv", "json"]
    dataset: str = Field(min_length=1, max_length=1_200_000)


class StartSimulation(DatasetInput):
    mode: Literal["direct", "batch"]


class TestDelivery(BaseModel):
    day: date
    phone: str = Field(pattern=r"^\+[1-9][0-9]{7,14}$")


def parse_dataset(payload: DatasetInput) -> list[tuple[datetime, str]]:
    try:
        if payload.format == "csv":
            reader = csv.DictReader(StringIO(payload.dataset.lstrip("\ufeff")), strict=True)
            if reader.fieldnames != ["timestamp", "transcript"]:
                raise ValueError
            rows = list(reader)
        else:
            rows = json.loads(payload.dataset)
            if not isinstance(rows, list):
                raise ValueError
        parsed = []
        for row in rows:
            if not isinstance(row, dict) or set(row) != {"timestamp", "transcript"}:
                raise ValueError
            stamp = datetime.fromisoformat(row["timestamp"])
            stamp = stamp.astimezone(UTC) if stamp.tzinfo else stamp.replace(tzinfo=UTC)
            transcript = row["transcript"]
            if not isinstance(transcript, str) or not transcript.strip() or len(transcript) > 10_000:
                raise ValueError
            parsed.append((stamp, transcript))
    except (ValueError, TypeError, OverflowError, csv.Error):
        raise HTTPException(
            422, "Use timestamp and transcript fields with valid ISO dates and non-empty transcripts "
                 "of at most 10,000 characters.",
        ) from None
    if not 1 <= len(parsed) <= MAX_CONVERSATIONS:
        raise HTTPException(422, f"Provide 1–{MAX_CONVERSATIONS} synthetic conversations.")
    start, end = min(stamp.date() for stamp, _ in parsed), max(stamp.date() for stamp, _ in parsed)
    if (end - start).days >= 90 or end == date.max:
        raise HTTPException(422, "The synthetic dataset must span at most 90 days.")
    return parsed


def dataset_summary(items: list[tuple[datetime, str]]) -> dict:
    days = [stamp.date().isoformat() for stamp, _ in items]
    return {"count": len(items), "start": min(days), "end": max(days)}


def _digest(items: list[tuple[datetime, str]]) -> str:
    encoded = json.dumps([(stamp.isoformat(), transcript) for stamp, transcript in items])
    return hashlib.sha256(encoded.encode()).hexdigest()


def _transcripts(run_id: str, items: list[tuple[datetime, str]]) -> dict[str, str]:
    return {str(uuid5(UUID(run_id), str(index))): transcript
            for index, (_, transcript) in enumerate(items)}


def _claim_group(store: ConversationStore, run_id: str, mode: str, now: datetime, session) -> dict | None:
    # Serialize chunk claims for a run. Existing in-flight groups must finish first.
    store.eval_runs.update_one({"_id": run_id}, {"$inc": {"revision": 1}}, session=session)
    if store.events.find_one(
        {"user_id": run_id, "scope": "eval", "status": {"$in": ["submitting", "pending"]}},
        session=session,
    ):
        return None
    limit = DIRECT_GROUP_SIZE if mode == "direct" else MAX_CONVERSATIONS
    pending = list(store.events.find(
        {"user_id": run_id, "scope": "eval", "status": "queued"},
        {"event_id": 1}, session=session,
    ).sort("sequence", 1).limit(limit))
    if not pending:
        return None
    job_id = uuid4().hex
    store.events.update_many(
        {"_id": {"$in": [event["_id"] for event in pending]}},
        {"$set": {"job_id": job_id, "status": "submitting", "attempt": 1, "received_at": now}},
        session=session,
    )
    job = {
        "_id": job_id, "user_id": run_id, "scope": "eval", "mode": mode,
        "attempts": {event["event_id"]: 1 for event in pending}, "created_at": now,
        "next_check_at": now + timedelta(minutes=2),
        "status": "uploading" if mode == "batch" else "direct",
    }
    store.jobs.insert_one(job, session=session)
    return job


def start_simulation(store: ConversationStore, mode: str, items: list[tuple[datetime, str]]) -> str:
    run_id = str(uuid4())
    now = datetime.now(UTC)
    transcripts = _transcripts(run_id, items)

    def create(session):
        store.eval_runs.insert_one({
            "_id": run_id, "mode": mode, "created_at": now, "dataset_digest": _digest(items),
            **dataset_summary(items),
        }, session=session)
        store.events.insert_many([
            {
                "_id": f"{run_id}:{key}", "user_id": run_id, "event_id": key, "scope": "eval",
                "sequence": index, "day": stamp.date().isoformat(), "occurred_at": stamp,
                "received_at": now, "status": "queued",
            }
            for index, (key, (stamp, _)) in enumerate(zip(transcripts, items))
        ], session=session)
        return _claim_group(store, run_id, mode, now, session) if mode == "batch" else None

    with store.db.client.start_session() as session:
        job = session.with_transaction(create)
    if job:
        submit_batch(store, job, transcripts)
    return run_id


def continue_direct(store: ConversationStore, run: dict, items: list[tuple[datetime, str]]) -> bool:
    if run["mode"] != "direct" or run["dataset_digest"] != _digest(items):
        raise HTTPException(409, "Resume with the same dataset used to start this direct run.")
    with store.db.client.start_session() as session:
        job = session.with_transaction(
            lambda tx: _claim_group(store, run["_id"], "direct", datetime.now(UTC), tx),
        )
    if job:
        run_direct(store, job, _transcripts(run["_id"], items))
    return job is not None


def run_summary(run: dict) -> dict:
    return {"id": run["_id"], **{key: run[key] for key in ("mode", "created_at", "count", "start", "end")}}


def historical_snapshots(run: dict, events: list[dict]) -> list[dict]:
    # Wait for the whole run to settle so older results cannot change displayed decisions.
    if len(events) != run["count"] or any(
        event["status"] not in {"completed", "failed"} for event in events
    ):
        return [{"day": day, "status": "waiting"} for day in sorted({item["day"] for item in events})]
    by_day = {}
    for event in events:
        by_day.setdefault(event["day"], []).append(event)
    snapshots = []
    for day, items in sorted(by_day.items()):
        complete = all(item["status"] == "completed" for item in items)
        snapshots.append({
            "_id": f"{run['_id']}:{day}", "user_id": run["_id"], "day": day,
            "status": "finalized" if complete else "incomplete",
            "scores": mean_scores(items) if complete else None,
            "conversation_count": len(items), "closed_at": run["created_at"],
            "delivery": run.get("delivery", {}).get(day),
        })
    complete_days = [row for row in snapshots if row["status"] == "finalized"]
    rebuilt, _, _ = rebuild_daily_alert_state([daily_record_from_snapshot(row) for row in complete_days])
    policy = AlertPolicy()
    for row, result in zip(complete_days, rebuilt):
        row["decision"] = ParentAlertDecision(
            child_user_id=result.child_user_id, target_day=result.day,
            should_send_push=result.should_send_alert, reason=result.alert_reason,
            deviations_in_window=result.deviations_in_window, gate_window_days=policy.gate_window_days,
            required_deviation_days=policy.required_deviation_days, message_count=result.message_count,
        ).model_dump(mode="json")
    return snapshots


def simulation_report(store: ConversationStore, run: dict) -> dict:
    events = store.eval_events(run["_id"])
    usage, totals = summarize_usage(events)
    return {
        **run_summary(run),
        "conversations": [event_view(row) for row in events], "usage": usage, "totals": totals,
        "queued": sum(row["status"] == "queued" for row in events),
        "days": day_views(
            events, historical_snapshots(run, events), start=date.fromisoformat(run["start"]),
            end=date.fromisoformat(run["end"]), now=datetime.now(UTC),
        ),
    }


def deliver_test_alert(store: ConversationStore, run: dict, payload: TestDelivery) -> str:
    day = payload.day.isoformat()
    snapshots = historical_snapshots(run, store.eval_events(run["_id"]))
    decision = next((row.get("decision") for row in snapshots if row["day"] == day), None)
    if not decision or not decision["should_send_push"]:
        raise HTTPException(409, "This simulated day has no alert to send.")
    field = f"delivery.{day}"
    claimed = store.eval_runs.update_one(
        {"_id": run["_id"], field: {"$exists": False}}, {"$set": {field: "sending"}},
    )
    if not claimed.modified_count:
        raise HTTPException(409, "This test alert already has a delivery attempt.")
    status = "review"
    try:
        result = send_parent_whatsapp_alert(
            decision=ParentAlertDecision.model_validate(decision),
            contact=ParentContact(uid=run["_id"], parent_phone=payload.phone),
        )
        if result.sent:
            status = "sent"
    finally:
        store.eval_runs.update_one({"_id": run["_id"]}, {"$set": {field: status}})
    return status
