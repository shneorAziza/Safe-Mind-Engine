from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import Field

from safe_mind.api.app_access import PhoneRequest, get_app_access
from safe_mind.api.conversation_usage import (
    EVENT_VIEW, LONG_CONTEXT_THRESHOLD, estimated_cost, event_view, usage_report,
)
from safe_mind.api.eval_conversations import (
    continue_run, create_simulation, get_simulation, list_simulations, preview_simulation,
)
from safe_mind.api.team_session import require_team
from safe_mind.core.config import settings
from safe_mind.storage.app_access import normalize_access_phone
from safe_mind.storage.conversations import get_conversation_store

pages = APIRouter(include_in_schema=False)
api = APIRouter(prefix="/admin/api", dependencies=[Depends(require_team)], include_in_schema=False)
ASSETS = Path(__file__).with_name("eval_assets")
NO_STORE = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}

api.add_api_route("/eval/runs/preview", preview_simulation, methods=["POST"])
api.add_api_route("/eval/runs", list_simulations, methods=["GET"])
api.add_api_route("/eval/runs", create_simulation, methods=["POST"], status_code=202)
api.add_api_route("/eval/runs/{run_id}", get_simulation, methods=["GET"])
api.add_api_route("/eval/runs/{run_id}/continue", continue_run, methods=["POST"])


@pages.get("/")
@pages.get("/admin")
@pages.get("/admin/parents/{approval_id}")
@pages.get("/eval")
def shell():
    return FileResponse(ASSETS / "admin.html", headers={
        **NO_STORE, "Referrer-Policy": "no-referrer",
        "Content-Security-Policy": (
            "default-src 'self'; script-src 'self' https://unpkg.com; "
            "style-src 'self' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; "
            "frame-ancestors 'none'; form-action 'self'; base-uri 'none'"
        ),
    })


@pages.get("/admin/assets/{filename}")
def asset(filename: str):
    if filename not in {"admin.js", "admin.css", "scenario.js", "safemind-logo.png"}:
        raise HTTPException(404)
    return FileResponse(ASSETS / filename, headers=NO_STORE)


@api.get("/session")
def session() -> dict:
    return {"authenticated": True}


class ParentInput(PhoneRequest):
    name: str = Field(min_length=1, max_length=120)


def _approval(approval_id: UUID) -> dict:
    row = get_app_access().db.app_phone_allowlist.find_one({"approval_id": approval_id.hex})
    if row is None:
        raise HTTPException(404, "המספר כבר אינו ברשימת המורשים.")
    return row


def _utc(value: datetime | None) -> datetime | None:
    return value.replace(tzinfo=UTC) if value and value.tzinfo is None else value


def _latest(*values) -> datetime | None:
    return max((_utc(item) for item in values if item is not None), default=None)


def _event_totals(store, ids: list[str]) -> dict:
    rows = store.events.aggregate([
        {"$match": {"user_id": {"$in": ids}, "scope": {"$ne": "eval"}}},
        {"$project": {"user_id": 1, "received_at": 1, "status": 1, "attempts": {
            "$objectToArray": {"$ifNull": ["$usage", {}]},
        }}},
        {"$group": {
            "_id": "$user_id", "conversations": {"$sum": 1}, "latest": {"$max": "$received_at"},
            "input": {"$sum": {"$sum": "$attempts.v.input_tokens"}},
            "output": {"$sum": {"$sum": "$attempts.v.output_tokens"}},
            "known": {"$sum": {"$size": {"$filter": {
                "input": "$attempts", "cond": {"$isNumber": "$$this.v.input_tokens"},
            }}}},
            "attempts": {"$sum": {"$size": "$attempts"}},
            "unmeasured": {"$sum": {"$cond": [{"$and": [
                {"$ne": ["$status", "skipped"]}, {"$eq": [{"$size": "$attempts"}, 0]},
            ]}, 1, 0]}},
        }},
    ])
    return {row["_id"]: row for row in rows}


def _device_costs(store, ids: list[str]) -> dict:
    """Sum by pricing tier, determined per attempt before combining tokens."""
    rows = store.events.aggregate([
        {"$match": {"user_id": {"$in": ids}, "scope": {"$ne": "eval"}}},
        {"$project": {"user_id": 1, "attempts": {"$objectToArray": {"$ifNull": ["$usage", {}]}}}},
        {"$unwind": "$attempts"},
        {"$match": {"attempts.v.input_tokens": {"$type": "number"}}},
        {"$group": {
            "_id": {
                "user": "$user_id", "model": "$attempts.v.model", "mode": "$attempts.v.mode",
                "long_context": {"$gt": ["$attempts.v.input_tokens", LONG_CONTEXT_THRESHOLD]},
            },
            "input_tokens": {"$sum": "$attempts.v.input_tokens"},
            "cached_input_tokens": {"$sum": "$attempts.v.cached_input_tokens"},
            "output_tokens": {"$sum": "$attempts.v.output_tokens"},
        }},
    ])
    totals = defaultdict(lambda: {"estimated_usd": None, "cost_partial": False})
    for row in rows:
        group = row["_id"]
        total = totals[group["user"]]
        cost = estimated_cost(
            {**row, "model": group.get("model") or "", "mode": group.get("mode")},
            long_context=group["long_context"],
        )
        if cost is None:
            total["cost_partial"] = True
        else:
            total["estimated_usd"] = (total["estimated_usd"] or 0) + cost
    return totals


def _parent_rows(approvals: list[dict]) -> list[dict]:
    store = get_conversation_store()
    parents = {row["_id"]: [] for row in approvals}
    projection = {
        "child_user_id": 1, "parent_phone": 1, "created_at": 1,
        "last_app_ping_at": 1, "previous_app_ping_at": 1, "last_app_login_at": 1, "token_hash": 1,
    }
    for device in store.db.app_users.find({}, projection):
        phone = normalize_access_phone(device.get("parent_phone"))
        if phone in parents:
            parents[phone].append(device)
    ids = [device["child_user_id"] for devices in parents.values() for device in devices]
    totals = _event_totals(store, ids)
    costs = _device_costs(store, ids)
    alerts = {
        row["_id"]: row["count"] for row in store.days.aggregate([
            {"$match": {
                "user_id": {"$in": ids}, "delivery": "sent",
                "delivery_message_id": {"$type": "string", "$ne": ""},
                "decision.should_send_push": True,
            }},
            {"$group": {"_id": "$user_id", "count": {"$sum": 1}}},
        ])
    }
    cutoff = datetime.now(UTC) - timedelta(hours=24)
    result = []
    for row in approvals:
        devices = []
        measured = 0
        for device in parents[row["_id"]]:
            uid = device["child_user_id"]
            stats = totals.get(uid, {})
            registered = _utc(device.get("created_at"))
            activity = _latest(
                device.get("last_app_ping_at"), device.get("last_app_login_at"),
                stats.get("latest"), registered,
            )
            known = stats.get("known", 0)
            measured += known
            partial = known < stats.get("attempts", 0) or bool(stats.get("unmeasured"))
            cost = costs.get(uid, {})
            devices.append({
                "id": uid, "registered_at": registered,
                "last_activity": _latest(activity, device.get("previous_app_ping_at")), "active": bool(
                    len(device.get("token_hash", "")) == 64 and activity and activity >= cutoff
                ),
                "conversations": stats.get("conversations", 0),
                "tokens": stats.get("input", 0) + stats.get("output", 0) if known else None,
                "usage_partial": partial,
                "estimated_usd": cost.get("estimated_usd"),
                "cost_partial": partial or cost.get("cost_partial", False),
                "alerts": alerts.get(uid, 0),
            })
        devices.sort(key=lambda device: device["registered_at"] or datetime.max.replace(tzinfo=UTC))
        estimates = [d["estimated_usd"] for d in devices if d["estimated_usd"] is not None]
        result.append({
            "id": row["approval_id"], "phone": row["_id"], "name": row.get("parent_name"),
            "status": ("active" if any(d["active"] for d in devices)
                       else "disconnected" if devices else "new"),
            "registered_at": min(
                (d["registered_at"] for d in devices if d["registered_at"]), default=None,
            ),
            "last_activity": _latest(*(d["last_activity"] for d in devices)),
            "conversations": sum(d["conversations"] for d in devices),
            "tokens": sum(d["tokens"] or 0 for d in devices) if measured else None,
            "usage_partial": any(d["usage_partial"] for d in devices),
            "estimated_usd": sum(estimates) if estimates else None,
            "cost_partial": any(d["cost_partial"] for d in devices),
            "alerts": sum(d["alerts"] for d in devices), "devices": devices,
        })
    return result


@api.get("/parents")
def parents() -> dict:
    rows = list(get_app_access().db.app_phone_allowlist.find().sort("_id", 1))
    return {"parents": _parent_rows(rows), "enforcement_enabled": settings.phone_allowlist_enabled}


@api.post("/parents", status_code=201)
def add_parent(payload: ParentInput) -> dict:
    phone = payload.normalized()
    if not payload.name.strip():
        raise HTTPException(422, "יש להזין שם הורה.")
    access = get_app_access()
    if not access.add(phone, payload.name.strip(), replace_name=False):
        raise HTTPException(409, "המספר כבר נמצא ברשימת המורשים.")
    return {"id": access.approval(phone)}


@api.get("/parents/{approval_id}")
def parent(approval_id: UUID) -> dict:
    return _parent_rows([_approval(approval_id)])[0]


@api.patch("/parents/{approval_id}")
def rename_parent(approval_id: UUID, payload: ParentInput) -> dict:
    if not payload.name.strip():
        raise HTTPException(422, "יש להזין שם הורה.")
    approval = _approval(approval_id)
    if payload.normalized() != approval["_id"]:
        raise HTTPException(422, "אפשר לעדכן כאן את שם ההורה.")
    result = get_app_access().db.app_phone_allowlist.update_one(
        {"_id": approval["_id"], "approval_id": approval_id.hex},
        {"$set": {"parent_name": payload.name.strip()}},
    )
    if not result.matched_count:
        raise HTTPException(404, "המספר כבר אינו ברשימת המורשים.")
    return {"updated": True}


@api.delete("/parents/{approval_id}")
def remove_parent(approval_id: UUID) -> dict:
    row = _approval(approval_id)
    return {"revoked_devices": get_app_access().remove(row["_id"], approval_id=approval_id.hex)}


@api.post("/parents/{approval_id}/purge")
def purge_parent(approval_id: UUID, confirmation: PhoneRequest) -> dict:
    result = get_app_access().purge(confirmation.normalized(), approval_id.hex)
    if result is None:
        raise HTTPException(409, "מספר הטלפון אינו תואם או שהפרופיל השתנה. יש לרענן ולבדוק שוב.")
    return result


def _check_device(approval_id: UUID, uid: UUID) -> str:
    row = _approval(approval_id)
    device = get_app_access().store.get_app_user_by_child_user_id(uid)
    if not device or normalize_access_phone(device.parent_phone) != row["_id"]:
        raise HTTPException(404, "המכשיר לא שייך להורה הזה.")
    return str(uid)


@api.get("/parents/{approval_id}/timeline")
def timeline(approval_id: UUID, device: UUID, start: date, end: date) -> dict:
    if end < start or (end - start).days >= 90 or end == date.max:
        raise HTTPException(422, "יש לבחור טווח של עד 90 ימים.")
    return usage_report(get_conversation_store(), _check_device(approval_id, device), start, end)


@api.get("/parents/{approval_id}/day")
def details(approval_id: UUID, device: UUID, day: date, cursor: UUID | None = None) -> dict:
    uid = _check_device(approval_id, device)
    filters = {"user_id": uid, "day": day.isoformat(), "scope": {"$ne": "eval"}}
    if cursor:
        filters["_id"] = {"$gt": f"{uid}:{cursor}"}
    rows = list(get_conversation_store().events.find(filters, EVENT_VIEW).sort("_id", 1).limit(51))
    return {
        "conversations": [event_view(row) for row in rows[:50]],
        "next_cursor": rows[49]["event_id"] if len(rows) > 50 else None,
    }
