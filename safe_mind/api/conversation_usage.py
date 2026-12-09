from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta

from safe_mind.alerts.conversation_days import daily_record_from_snapshot, mean_scores
from safe_mind.alerts.engine import metric_deviations, rebuild_daily_alert_state
from safe_mind.alerts.models import AlertPolicy
from safe_mind.analysis.conversations import MODEL
from safe_mind.storage.conversations import ConversationStore, alert_cutoff
from safe_mind.storage.models import DailySignalRecord

PRICES_PER_MILLION = {"batch": (0.05, 0.005, 0.25), "direct": (0.10, 0.01, 0.50)}
LONG_CONTEXT_THRESHOLD = 272_000
Calibration = tuple[list[DailySignalRecord], dict[str, float] | None]


def estimated_cost(usage: dict, *, long_context: bool | None = None) -> float | None:
    model = usage["model"]
    rates = PRICES_PER_MILLION.get(usage["mode"])
    if (model != MODEL and not model.startswith(f"{MODEL}-")) or "input_tokens" not in usage or not rates:
        return None
    rate, cached_rate, output_rate = rates
    if long_context is None:
        long_context = usage["input_tokens"] > LONG_CONTEXT_THRESHOLD
    if long_context:
        rate, cached_rate, output_rate = rate * 2, cached_rate * 2, output_rate * 1.5
    cached = usage["cached_input_tokens"]
    return (
        (usage["input_tokens"] - cached) * rate
        + cached * cached_rate + usage["output_tokens"] * output_rate
    ) / 1_000_000


def summarize_usage(events) -> tuple[list[dict], dict]:
    grouped_usage = {}
    totals = dict.fromkeys(
        ("attempts", "input_tokens", "cached_input_tokens", "output_tokens",
         "missing_usage", "unpriced_attempts", "estimated_usd", "awaiting_usage"), 0,
    )
    for event in events:
        day = event["received_at"].date().isoformat()
        if event["status"] in {"queued", "submitting", "pending"}:
            totals["awaiting_usage"] += 1
        for usage in event.get("usage", {}).values():
            key = (day, usage["model"], usage["mode"])
            row = grouped_usage.setdefault(key, {
                "day": day, "model": usage["model"], "mode": usage["mode"], "attempts": 0,
                "input_tokens": 0, "cached_input_tokens": 0, "output_tokens": 0,
                "missing_usage": 0, "unpriced_attempts": 0, "estimated_usd": 0.0,
            })
            row["attempts"] += 1
            if "input_tokens" not in usage:
                row["missing_usage"] += 1
                continue
            for token in ("input_tokens", "cached_input_tokens", "output_tokens"):
                row[token] += usage[token]
            cost = estimated_cost(usage)
            if cost is None:
                row["unpriced_attempts"] += 1
            else:
                row["estimated_usd"] += cost

    usage_rows = [grouped_usage[key] for key in sorted(grouped_usage)]
    for key in totals.keys() - {"awaiting_usage"}:
        totals[key] = sum(row[key] for row in usage_rows)
    return usage_rows, totals


EVENT_VIEW = {
    "event_id": 1, "occurred_at": 1, "received_at": 1, "status": 1,
    "scores": 1, "usage": 1, "alert_eligible": 1, "sequence": 1, "reason": 1,
}


def event_view(event: dict) -> dict:
    # Explicit allowlist: source text and provider artifacts are not exposed by Eval.
    return {
        **{key: event[key] for key in EVENT_VIEW if key in event and key != "usage"},
        "attempts": [
            {
                "attempt": int(key.split("_")[-1]), "estimated_usd": estimated_cost(usage),
                **{field: usage.get(field) for field in (
                    "model", "mode", "input_tokens", "output_tokens", "cached_input_tokens",
                )},
                **{field: usage[field] for field in ("failure_stage", "failure_code", "http_status") if field in usage},
            }
            for key, usage in sorted(event.get("usage", {}).items())
        ],
    }


def _calibration(snapshots, policy: AlertPolicy) -> Calibration:
    rows = sorted((row for row in snapshots if row["status"] == "finalized"), key=lambda row: row["day"])
    records = [daily_record_from_snapshot(row) for row in rows[:policy.baseline_calibration_days]]
    _, scores, _ = rebuild_daily_alert_state(records, policy=policy)
    return records, scores


def day_views(
    events, snapshots, *, start: date, end: date, now: datetime,
    calibration: Calibration | None = None,
) -> list[dict]:
    by_day = defaultdict(list)
    for event in events:
        by_day[event["day"]].append(event)
    by_snapshot = {item["day"]: item for item in snapshots}
    policy = AlertPolicy()
    baseline_days = policy.baseline_calibration_days
    baseline_records, baseline = calibration if calibration is not None else _calibration(by_snapshot.values(), policy)
    calibration_days = {record.day for record in baseline_records}
    days = []
    for offset in range((end - start).days + 1):
        day = start + timedelta(days=offset)
        key = day.isoformat()
        items = by_day[key]
        snapshot = by_snapshot.get(key, {})
        status = snapshot.get("status") or ("history_only" if items else "empty")
        if status == "open" and now >= alert_cutoff(day):
            status = "waiting"
        progress = sum(record.day <= day for record in baseline_records)
        reference = baseline if progress == baseline_days else None
        decision = snapshot.get("decision")
        coverage = snapshot.get("coverage")
        finalized_scores = snapshot.get("scores") if status == "finalized" else None
        deviations = {}
        if (
            status == "finalized" and day not in calibration_days and decision
            and decision.get("reason") != "insufficient_baseline"
            and reference is not None and finalized_scores is not None
        ):
            deviations = {
                metric: finalized_scores[metric] - reference[metric]
                for metric in metric_deviations(
                    daily_scores=finalized_scores, baseline_scores=reference, policy=policy,
                )
                if metric in finalized_scores and metric in reference
            }
        completed = sum(item["status"] == "completed" for item in items)
        failed = sum(item["status"] == "failed" for item in items)
        skipped = sum(item["status"] == "skipped" for item in items)
        days.append({
            "day": key, "status": status, "conversations": len(items),
            "completed": completed, "failed": failed, "skipped": skipped,
            "pending": len(items) - completed - failed - skipped,
            "incomplete_reasons": snapshot.get("incomplete_reasons", {}),
            "late": sum(item.get("alert_eligible") is False for item in items),
            "scores": snapshot.get("scores") if coverage is not None else mean_scores(items),
            "coverage": coverage, "finalized_scores": finalized_scores,
            "finalized_count": (coverage["scored"] if coverage is not None else snapshot.get("conversation_count"))
            if status == "finalized" else None,
            "baseline": reference, "baseline_progress": progress, "baseline_goal": baseline_days,
            "is_baseline_day": day in calibration_days,
            "decision": decision, "deviations": deviations, "delivery": snapshot.get("delivery"),
            "usage": summarize_usage(items)[1],
        })
    return days


def usage_report(store: ConversationStore, user_id: str, start: date, end: date) -> dict:
    scope = {"user_id": user_id, "scope": {"$ne": "eval"}}
    usage, totals = summarize_usage(store.events.find({
        **scope,
        "received_at": {
            "$gte": datetime.combine(start, time.min, tzinfo=UTC),
            "$lt": datetime.combine(end + timedelta(days=1), time.min, tzinfo=UTC),
        },
    }, {"received_at": 1, "usage": 1, "status": 1}))
    events = store.events.find({
        **scope, "day": {"$gte": start.isoformat(), "$lte": end.isoformat()},
    }, {"day": 1, "received_at": 1, "status": 1, "scores": 1, "usage": 1, "alert_eligible": 1})
    policy = AlertPolicy()
    calibration = _calibration(store.days.find({
        "user_id": user_id, "status": "finalized",
    }).sort("day", 1).limit(policy.baseline_calibration_days), policy)
    baseline_records, baseline_scores = calibration
    snapshots = store.days.find({
        "user_id": user_id, "day": {"$gte": start.isoformat(), "$lte": end.isoformat()},
    })
    return {
        "user_id": user_id, "usage": usage, "totals": totals,
        "baseline": {
            "scores": baseline_scores,
            "complete_days": len(baseline_records),
            "required_days": policy.baseline_calibration_days,
        },
        "days": day_views(events, snapshots, start=start, end=end, now=datetime.now(UTC), calibration=calibration),
    }
