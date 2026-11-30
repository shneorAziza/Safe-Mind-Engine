from datetime import date
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse

from safe_mind.api.conversation_usage import EVENT_VIEW, event_view, usage_report
from safe_mind.api.eval_simulation import (
    DatasetInput, StartSimulation, TestDelivery, continue_simulation, deliver_test_alert,
    parse_dataset, preview_dataset, run_summary, simulation_report, start_simulation,
)
from safe_mind.core.config import settings
from safe_mind.storage.conversations import ConversationStore, get_conversation_store

router = APIRouter()
ASSETS = Path(__file__).with_name("eval_assets")


def _store() -> ConversationStore:
    if settings.signal_store_provider != "mongodb":
        raise HTTPException(503, "Conversation Eval requires MongoDB.")
    return get_conversation_store()


@router.get("/eval/assets/{filename}", include_in_schema=False)
def eval_asset(filename: str):
    if filename != "dashboard.js":
        raise HTTPException(404)
    return FileResponse(ASSETS / filename, headers={"Cache-Control": "no-store"})


@router.get("/eval/conversations/users")
def eval_users() -> dict:
    if settings.signal_store_provider != "mongodb":
        return {"users": [], "available": False}
    store = _store()
    latest_days = {
        item["_id"]: item.get("last_day") for item in store.events.aggregate([
            {"$match": {"scope": {"$ne": "eval"}}},
            {"$group": {"_id": "$user_id", "last_seen": {"$max": "$received_at"},
                        "last_day": {"$max": "$day"}}},
            {"$sort": {"last_seen": -1}},
        ])
    }
    names = {
        item["child_user_id"]: item.get("name")
        for item in store.db.app_users.find(
            {"child_user_id": {"$in": list(latest_days)}},
            {"child_user_id": 1, "name": 1},
        )
    }
    return {
        "users": [
            {"id": uid, "name": names.get(uid), "last_day": day}
            for uid, day in latest_days.items()
        ],
        "available": True,
    }


@router.get("/eval/conversations/usage/data")
def eval_timeline(child_user_id: UUID, start: date, end: date) -> dict:
    if end < start or (end - start).days >= 90 or end == date.max:
        raise HTTPException(422, "Provide a date range of up to 90 days.")
    return usage_report(_store(), str(child_user_id), start, end)


@router.get("/eval/conversations/day")
def eval_day(
    child_user_id: UUID, day: date, cursor: str | None = None,
    limit: int = Query(default=50, ge=1, le=100),
) -> dict:
    uid = str(child_user_id)
    filters = {"user_id": uid, "day": day.isoformat(), "scope": {"$ne": "eval"}}
    if cursor:
        try:
            filters["_id"] = {"$gt": f"{uid}:{UUID(cursor)}"}
        except ValueError:
            raise HTTPException(422, "Invalid conversation cursor.") from None
    rows = list(_store().events.find(filters, EVENT_VIEW).sort("_id", 1).limit(limit + 1))
    return {
        "conversations": [event_view(row) for row in rows[:limit]],
        "next_cursor": rows[limit - 1]["event_id"] if len(rows) > limit else None,
    }


def _run(store: ConversationStore, run_id: UUID) -> dict:
    run = store.eval_runs.find_one({"_id": str(run_id)})
    if not run:
        raise HTTPException(404, "Simulation run not found.")
    return run


@router.post("/eval/conversations/simulations/preview")
def preview_simulation(payload: DatasetInput) -> dict:
    return preview_dataset(payload, parse_dataset(payload))


@router.get("/eval/conversations/simulations")
def list_simulations() -> dict:
    store = _store()
    runs = list(store.eval_runs.find().sort("created_at", -1).limit(20))
    stats = {
        row["_id"]: row for row in store.events.aggregate([
            {"$match": {"user_id": {"$in": [run["_id"] for run in runs]}, "scope": "eval"}},
            {"$group": {"_id": "$user_id",
                        "finished": {"$sum": {"$cond": [
                            {"$in": ["$status", ["completed", "failed"]]}, 1, 0,
                        ]}}}},
        ])
    }
    return {"runs": [
        {**run_summary(run), "finished": stats.get(run["_id"], {}).get("finished", 0),
         "delivery_pending": bool(run.get("auto_delivery_pending"))}
        for run in runs
    ], "auto_delivery_available": settings.eval_auto_delivery}


@router.post("/eval/conversations/simulations", status_code=202)
def create_simulation(payload: StartSimulation) -> dict:
    items = parse_dataset(payload)
    preview = preview_dataset(payload, items)
    if preview["issues"]:
        raise HTTPException(422, preview["issues"][0])
    if not settings.openai_api_key:
        raise HTTPException(503, "An OpenAI API key is required to run a simulation.")
    if payload.delivery_phone or payload.delivery_confirmed:
        if not payload.delivery_phone or not payload.delivery_confirmed:
            raise HTTPException(422, "יש להזין מספר בדיקה ולאשר אותו לפני ההרצה.")
        if not settings.eval_auto_delivery:
            raise HTTPException(503, "מסירת WhatsApp אוטומטית אינה זמינה בסביבה זו.")
    return {"id": start_simulation(
        _store(), payload.mode, items, expected_alert_days=payload.expected_alert_days,
        prepare_only=payload.prepare_only, delivery_phone=payload.delivery_phone,
    )}


@router.get("/eval/conversations/simulations/{run_id}")
def get_simulation(run_id: UUID) -> dict:
    store = _store()
    return simulation_report(store, _run(store, run_id))


@router.post("/eval/conversations/simulations/{run_id}/continue")
def continue_run(run_id: UUID, payload: DatasetInput) -> dict:
    store = _store()
    if not settings.openai_api_key:
        raise HTTPException(503, "An OpenAI API key is required to resume a simulation.")
    run = _run(store, run_id)
    if run["mode"] == "batch" and not run.get("prepared"):
        raise HTTPException(409, "הרצת Batch זו כבר הוגשה לספק.")
    return {"processed": continue_simulation(store, run, parse_dataset(payload))}


@router.post("/eval/conversations/simulations/{run_id}/test-delivery")
def test_delivery(run_id: UUID, payload: TestDelivery) -> dict:
    store = _store()
    return {"delivery": deliver_test_alert(store, _run(store, run_id), payload)}
