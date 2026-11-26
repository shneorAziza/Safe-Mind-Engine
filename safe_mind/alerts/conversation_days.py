from collections import Counter
from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID

from safe_mind.alerts.engine import SCORE_KEYS, evaluate_parent_alert
from safe_mind.alerts.models import ParentAlertDecision
from safe_mind.core.metrics import metrics
from safe_mind.integrations.parent_contacts import ParentContact
from safe_mind.integrations.whatsapp import send_parent_whatsapp_alert
from safe_mind.storage.conversations import ConversationStore, alert_cutoff
from safe_mind.storage.models import DailySignalRecord


def mean_scores(events: list[dict]) -> dict | None:
    scored = [event["scores"] for event in events if event["status"] == "completed"]
    if not scored:
        return None
    return {key: sum(scores[key] for scores in scored) / len(scored) for key in SCORE_KEYS}


def finalize_conversation_days(store: ConversationStore, now: datetime) -> dict:
    summary = {"finalized": 0, "incomplete": 0, "waiting": 0}
    latest_day = now.date() - timedelta(days=1 if now.time() >= time(0, 5) else 2)
    candidates = store.days.find({
        "status": "open", "day": {"$lte": latest_day.isoformat()},
    }).sort([("day", 1), ("user_id", 1)])
    waiting = set()
    for candidate in candidates:
        user_id, day_key = candidate["user_id"], candidate["day"]
        if user_id in waiting:
            continue
        day = date.fromisoformat(day_key)
        cutoff = alert_cutoff(day)
        events = list(store.events.find({
            "user_id": user_id, "day": day_key, "alert_eligible": True,
        }, {"status": 1, "scores": 1}))
        if not events:
            continue
        complete = all(event["status"] == "completed" for event in events)
        if not complete and now < cutoff + timedelta(hours=26):
            waiting.add(user_id)
            summary["waiting"] += 1
            continue
        row = {
            "_id": candidate["_id"], "day": day_key, "user_id": user_id,
            "status": "finalized" if complete else "incomplete",
            "closed_at": now, "conversation_count": len(events),
        }
        if complete:
            row["scores"] = mean_scores(events)
            previous = store.days.find({
                "user_id": user_id, "status": "finalized", "day": {"$lt": day_key},
            }).sort("day", 1)
            decision = evaluate_parent_alert(
                child_user_id=UUID(user_id), target_day=day,
                records=[daily_record_from_snapshot(record) for record in previous]
                + [daily_record_from_snapshot(row)],
            )
            row["decision"] = decision.model_dump(mode="json")
            if decision.should_send_push:
                row["delivery"] = "ready"
        else:
            row["incomplete_reasons"] = dict(Counter(
                {"skipped": "daily_conversation_limit", "failed": "processing_failed"}.get(
                    event["status"], "missing_at_deadline",
                )
                for event in events if event["status"] != "completed"
            ))
        saved = store.days.replace_one(
            {"_id": row["_id"], "status": "open", "revision": candidate["revision"]}, row,
        )
        if not saved.modified_count:
            waiting.add(user_id)
            continue
        summary[row["status"]] += 1
        metrics.increment(f"conversation.day.{row['status']}")
    return summary


def daily_record_from_snapshot(row: dict) -> DailySignalRecord:
    return DailySignalRecord(
        id=row["_id"], child_user_id=UUID(row["user_id"]), day=date.fromisoformat(row["day"]),
        created_at=row["closed_at"], updated_at=row["closed_at"],
        scores=row["scores"], message_count=row["conversation_count"],
    )


def deliver_conversation_alerts(store: ConversationStore, signal_store) -> dict:
    summary = {"whatsapp_sent": 0, "whatsapp_review": 0}
    stale = store.days.update_many(
        {"delivery": "sending", "delivery_at": {"$lt": datetime.now(UTC) - timedelta(minutes=30)}},
        {"$set": {"delivery": "review"}},
    )
    summary["whatsapp_review"] += stale.modified_count
    while row := store.days.find_one_and_update(
        {"delivery": "ready"}, {"$set": {"delivery": "sending", "delivery_at": datetime.now(UTC)}},
        sort=[("day", 1)],
    ):
        decision = ParentAlertDecision.model_validate(row["decision"])
        user = signal_store.get_app_user_by_child_user_id(decision.child_user_id)
        result = None
        if user:
            result = send_parent_whatsapp_alert(
                decision=decision,
                contact=ParentContact(uid=str(user.child_user_id), parent_phone=user.parent_phone),
            )
        sent = result is not None and result.sent
        store.days.update_one({"_id": row["_id"]}, {"$set": {
            "delivery": "sent" if sent else "review",
            "delivery_message_id": result.message_id if sent else None,
        }})
        summary["whatsapp_sent" if sent else "whatsapp_review"] += 1
    return summary
