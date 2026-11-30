import csv
import hashlib
import json
import re
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from io import StringIO
from typing import Literal
from uuid import UUID, uuid4, uuid5

from fastapi import HTTPException
from pydantic import BaseModel, Field
from pymongo import ReturnDocument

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
SCENARIO_DAYS = 18
CONVERSATIONS_PER_DAY = 3
PHONE_PATTERN = r"^\+[1-9][0-9]{7,14}$"
GUIDED_TIMESTAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|\+00:00)$")
FINAL_STATES = {"completed", "failed"}


class DatasetInput(BaseModel):
    format: Literal["csv", "json"]
    dataset: str = Field(min_length=1, max_length=1_200_000)
    scenario_start: date | None = None
    expected_alert_days: list[date] = Field(default_factory=list, max_length=18)


class StartSimulation(DatasetInput):
    mode: Literal["direct", "batch"]
    prepare_only: bool = False
    delivery_phone: str | None = Field(default=None, pattern=PHONE_PATTERN)
    delivery_confirmed: bool = False


class TestDelivery(BaseModel):
    day: date
    phone: str = Field(pattern=PHONE_PATTERN)


def parse_dataset(payload: DatasetInput) -> list[tuple[datetime, str]]:
    record = None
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
        for record, row in enumerate(rows, 1):
            if not isinstance(row, dict) or set(row) != {"timestamp", "transcript"}:
                raise ValueError
            if payload.scenario_start and (
                payload.format != "json" or not GUIDED_TIMESTAMP.fullmatch(row["timestamp"])
            ):
                raise ValueError
            stamp = datetime.fromisoformat(row["timestamp"])
            stamp = stamp.astimezone(UTC) if stamp.tzinfo else stamp.replace(tzinfo=UTC)
            transcript = row["transcript"]
            if not isinstance(transcript, str) or not transcript.strip() or len(transcript) > 10_000:
                raise ValueError
            parsed.append((stamp, transcript))
    except (ValueError, TypeError, OverflowError, csv.Error):
        if record is not None and payload.scenario_start:
            raise HTTPException(
                422, f"רשומה {record}: נדרשים timestamp ב־UTC ו־transcript לא ריק עד 10,000 תווים.",
            ) from None
        position = f" רשומה {record}." if record is not None else ""
        raise HTTPException(422, "Use timestamp and transcript fields with valid ISO dates "
                            "and non-empty transcripts of at most 10,000 characters."
                            + position) from None
    if not 1 <= len(parsed) <= MAX_CONVERSATIONS:
        raise HTTPException(422, f"Provide 1–{MAX_CONVERSATIONS} synthetic conversations.")
    start, end = min(stamp.date() for stamp, _ in parsed), max(stamp.date() for stamp, _ in parsed)
    if (end - start).days >= 90 or end == date.max:
        raise HTTPException(422, "The synthetic dataset must span at most 90 days.")
    return parsed


def dataset_summary(items: list[tuple[datetime, str]]) -> dict:
    days = [stamp.date().isoformat() for stamp, _ in items]
    return {"count": len(items), "start": min(days), "end": max(days)}


def preview_dataset(payload: DatasetInput, items: list[tuple[datetime, str]]) -> dict:
    summary = dataset_summary(items)
    counts = Counter(stamp.date() for stamp, _ in items)
    expected = sorted(set(payload.expected_alert_days))
    issues = []
    if payload.scenario_start:
        start = payload.scenario_start
        if start > date.max - timedelta(days=SCENARIO_DAYS):
            raise HTTPException(422, "תאריך תחילת התרחיש מחוץ לטווח.")
        days = [start + timedelta(days=index) for index in range(SCENARIO_DAYS)]
        for day in sorted(set(days) | counts.keys()):
            goal = CONVERSATIONS_PER_DAY if day in days else 0
            if counts[day] != goal:
                issues.append(f"{day}: התקבלו {counts[day]} שיחות, נדרשות {goal}.")
        duplicate_transcripts = Counter((stamp.date(), text.strip()) for stamp, text in items)
        for day in sorted({day for (day, _), count in duplicate_transcripts.items() if count > 1}):
            issues.append(f"{day}: יש להזין שיחות שונות באותו יום.")
        offsets = [(day - start).days for day in expected]
        if any(offset < 12 or offset >= SCENARIO_DAYS for offset in offsets) or any(
            right - left < 4 for left, right in zip(offsets, offsets[1:])
        ):
            issues.append("נדרשים עשרה ימי בסיס, שלושה ימי חריגה ויום רגוע בין רצפים.")
    else:
        start, end = min(counts), max(counts)
        days = [start + timedelta(days=index) for index in range((end - start).days + 1)]
        if any(not start <= day <= end for day in expected):
            issues.append("ימי ההתראה הצפויים חייבים להיות בטווח של ה־Dataset.")
    return {
        **summary, "days": [{"day": day.isoformat(), "count": counts[day]} for day in days],
        "issues": issues,
    }


def _digest(items: list[tuple[datetime, str]]) -> str:
    encoded = json.dumps([(stamp.isoformat(), transcript) for stamp, transcript in items])
    return hashlib.sha256(encoded.encode()).hexdigest()


def _transcripts(run_id: str, items: list[tuple[datetime, str]]) -> dict[str, str]:
    return {str(uuid5(UUID(run_id), str(index))): transcript
            for index, (_, transcript) in enumerate(items)}


def _claim_group(
    store: ConversationStore, run_id: str, mode: str, now: datetime, session,
    *, direct_limit: int = DIRECT_GROUP_SIZE,
) -> dict | None:
    # Serialize chunk claims for a run. Existing in-flight groups must finish first.
    store.eval_runs.update_one({"_id": run_id}, {"$inc": {"revision": 1}}, session=session)
    if store.events.find_one(
        {"user_id": run_id, "scope": "eval", "status": {"$in": ["submitting", "pending"]}},
        session=session,
    ):
        return None
    limit = direct_limit if mode == "direct" else MAX_CONVERSATIONS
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


def start_simulation(
    store: ConversationStore, mode: str, items: list[tuple[datetime, str]],
    *, expected_alert_days: list[date] | None = None, prepare_only: bool = False,
    delivery_phone: str | None = None,
) -> str:
    run_id = str(uuid4())
    now = datetime.now(UTC)
    transcripts = _transcripts(run_id, items)

    def create(session):
        delivery = {
            "auto_delivery": True, "auto_delivery_pending": True, "delivery_phone": delivery_phone,
            "delivery_target": "••••" + delivery_phone[-4:], "auto_delivery_check_at": now,
        } if delivery_phone else {}
        store.eval_runs.insert_one({
            "_id": run_id, "mode": mode, "created_at": now, "dataset_digest": _digest(items),
            "expected_alert_days": sorted({day.isoformat() for day in expected_alert_days or []}),
            "prepared": prepare_only, **delivery,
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
        if mode == "batch" and not prepare_only:
            return _claim_group(store, run_id, mode, now, session)
        return None

    with store.db.client.start_session() as session:
        job = session.with_transaction(create)
    if job:
        submit_batch(store, job, transcripts)
    return run_id


def continue_simulation(
    store: ConversationStore, run: dict, items: list[tuple[datetime, str]],
) -> bool:
    if run["dataset_digest"] != _digest(items):
        raise HTTPException(409, "להמשך ההרצה יש להדביק את אותו JSON בדיוק.")
    with store.db.client.start_session() as session:
        job = session.with_transaction(
            lambda tx: _claim_group(
                store, run["_id"], run["mode"], datetime.now(UTC), tx,
                direct_limit=1 if run.get("prepared") else DIRECT_GROUP_SIZE,
            ),
        )
    if job is None:
        return False
    transcripts = _transcripts(run["_id"], items)
    if run["mode"] == "batch":
        submit_batch(store, job, transcripts)
    else:
        run_direct(store, job, transcripts)
    return True


def run_summary(run: dict) -> dict:
    return {
        "id": run["_id"], **{key: run[key] for key in ("mode", "created_at", "count", "start", "end")},
        "expected_alert_days": run.get("expected_alert_days", []),
        "auto_delivery": run.get("auto_delivery", False), "delivery_target": run.get("delivery_target"),
    }


def historical_snapshots(run: dict, events: list[dict]) -> list[dict]:
    # Wait for the whole run to settle so older results cannot change displayed decisions.
    if len(events) != run["count"] or any(
        event["status"] not in FINAL_STATES for event in events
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
        if run.get("auto_delivery_pending") and result.should_send_alert and not row["delivery"]:
            row["delivery"] = "ready"
    return snapshots


def simulation_report(store: ConversationStore, run: dict) -> dict:
    events = store.eval_events(run["_id"])
    usage, totals = summarize_usage(events)
    return {
        **run_summary(run),
        "conversations": [event_view(row) for row in events], "usage": usage, "totals": totals,
        "queued": sum(row["status"] == "queued" for row in events),
        "finished": sum(row["status"] in FINAL_STATES for row in events),
        "delivery_pending": bool(run.get("auto_delivery_pending")),
        "days": day_views(
            events, historical_snapshots(run, events), start=date.fromisoformat(run["start"]),
            end=date.fromisoformat(run["end"]), now=datetime.now(UTC),
        ),
    }


def deliver_test_alert(store: ConversationStore, run: dict, payload: TestDelivery) -> str:
    if run.get("auto_delivery"):
        raise HTTPException(409, "הרצה זו מנוהלת באמצעות השליחה האוטומטית.")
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


def process_auto_delivery(store: ConversationStore, *, limit: int = 4, send_limit: int = 2) -> dict:
    now = datetime.now(UTC)
    summary = {"eval_whatsapp_accepted": 0, "eval_whatsapp_review": 0}
    attempts = 0
    for _ in range(limit):
        run = store.eval_runs.find_one_and_update(
            {"auto_delivery_pending": True, "auto_delivery_check_at": {"$lte": now}},
            {"$set": {"auto_delivery_check_at": now + timedelta(minutes=4)}},
            sort=[("auto_delivery_check_at", 1)], return_document=ReturnDocument.AFTER,
        )
        if not run:
            break
        snapshots = historical_snapshots(run, store.eval_events(run["_id"]))
        if not snapshots or any(row["status"] == "waiting" for row in snapshots):
            continue
        alerts = [row for row in snapshots if (row.get("decision") or {}).get("should_send_push")]
        for row in alerts:
            day = row["day"]
            field, lease = f"delivery.{day}", f"delivery_claimed_at.{day}"
            stale = store.eval_runs.update_one(
                {"_id": run["_id"], field: "sending", lease: {"$lt": now - timedelta(minutes=10)}},
                {"$set": {field: "review"}},
            )
            summary["eval_whatsapp_review"] += stale.modified_count
            if attempts >= send_limit:
                continue
            claim = store.eval_runs.update_one(
                {"_id": run["_id"], field: {"$exists": False}},
                {"$set": {field: "sending", lease: now}},
            )
            if not claim.modified_count:
                continue
            attempts += 1
            state = "review"
            try:
                result = send_parent_whatsapp_alert(
                    decision=ParentAlertDecision.model_validate(row["decision"]),
                    contact=ParentContact(uid=run["_id"], parent_phone=run["delivery_phone"]),
                )
                if result.sent and result.message_id:
                    state = "sent"
            except Exception:
                # A send may have reached the provider even if the response was lost.
                pass
            store.eval_runs.update_one({"_id": run["_id"], field: "sending"}, {"$set": {field: state}})
            summary["eval_whatsapp_accepted" if state == "sent" else "eval_whatsapp_review"] += 1
        current = store.eval_runs.find_one({"_id": run["_id"]}, {"delivery": 1})
        if all(current.get("delivery", {}).get(row["day"]) in {"sent", "review"} for row in alerts):
            store.eval_runs.update_one(
                {"_id": run["_id"]},
                {"$set": {"auto_delivery_pending": False}, "$unset": {"delivery_phone": ""}},
            )
        if attempts >= send_limit:
            break
    return summary
