"""Compare coverage policies using stored scores, without writes or delivery."""

import argparse
import json
from collections import defaultdict
from uuid import UUID

from pymongo import MongoClient

from safe_mind.alerts.conversation_days import (
    daily_record_from_snapshot,
    has_sufficient_coverage,
    mean_scores,
    score_coverage,
)
from safe_mind.alerts.engine import rebuild_daily_alert_state
from safe_mind.alerts.models import AlertPolicy
from safe_mind.core.config import settings


def compare(db, user_id: str) -> dict:
    days = list(db.conversation_days.find(
        {"user_id": user_id, "status": {"$in": ["finalized", "incomplete"]}},
        {"day": 1, "user_id": 1, "status": 1, "scores": 1, "coverage": 1, "conversation_count": 1,
         "closed_at": 1, "decision.should_send_push": 1},
    ).sort("day", 1))
    events_by_day = defaultdict(list)
    for event in db.conversation_events.find(
        {"user_id": user_id, "alert_eligible": True, "day": {"$in": [day["day"] for day in days]}},
        {"_id": 0, "day": 1, "status": 1, "scores": 1},
    ):
        events_by_day[event["day"]].append(event)

    summaries, candidate = [], []
    for day in days:
        events = events_by_day[day["day"]]
        coverage = day.get("coverage") or score_coverage(events)
        # An old finalized day already has an immutable score and decision.
        qualified = day["status"] == "finalized" or has_sufficient_coverage(coverage)
        summaries.append({"day": day["day"], "existing_status": day["status"], **coverage, "qualifies": qualified})
        if qualified:
            saved = day["status"] == "finalized" or "coverage" in day
            scores = day.get("scores") if saved else mean_scores(events)
            candidate.append(daily_record_from_snapshot({**day, "scores": scores, "coverage": coverage}))

    simulated, _, _ = rebuild_daily_alert_state(candidate)
    baseline_days = AlertPolicy().baseline_calibration_days
    return {
        "closed_days": len(days),
        "existing_baseline_days": [d["day"] for d in days if d["status"] == "finalized"][:baseline_days],
        "proposed_baseline_days": [d.day for d in simulated if d.is_baseline_day],
        "existing_alert_days": [d["day"] for d in days if d.get("decision", {}).get("should_send_push")],
        "proposed_alert_days": [d.day for d in simulated if d.should_send_alert],
        "days": summaries,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parent-id", required=True, type=UUID)
    args = parser.parse_args()
    if not settings.mongodb_uri:
        parser.error("Configure the MongoDB connection for the intended environment.")
    with MongoClient(settings.mongodb_uri, serverSelectionTimeoutMS=8000, socketTimeoutMS=15000) as client:
        db = client[settings.mongodb_database]
        approval = db.app_phone_allowlist.find_one({"approval_id": args.parent_id.hex}, {"_id": 1})
        if not approval:
            parser.error("Parent approval was not found in the selected database.")
        devices = db.app_users.find({"parent_phone": approval["_id"]}, {"_id": 0, "child_user_id": 1}).sort("created_at", 1)
        output = [compare(db, row["child_user_id"]) for row in devices]
    print(json.dumps(output, default=str, indent=2))


if __name__ == "__main__":
    main()
