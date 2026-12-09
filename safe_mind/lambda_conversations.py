import json
from datetime import UTC, datetime

from safe_mind.alerts.conversation_days import deliver_conversation_alerts, finalize_conversation_days
from safe_mind.analysis.conversations import poll_conversation_jobs
from safe_mind.api.eval_simulation import process_auto_delivery
from safe_mind.core.config import settings
from safe_mind.storage.conversations import get_conversation_store
from safe_mind.storage.factory import get_signal_store


def handler(event, context):
    store = get_conversation_store()
    now = datetime.now(UTC)
    summary = {
        **poll_conversation_jobs(store, now),
        **finalize_conversation_days(
            store, datetime.now(UTC), coverage_enabled=settings.conversation_coverage_enabled,
        ),
    }
    oldest = store.jobs.find_one(
        {"status": {"$nin": ["cleanup", "done"]}}, sort=[("created_at", 1)],
    )
    summary["oldest_job_seconds"] = (
        max(0, int((now - oldest["created_at"].replace(tzinfo=UTC)).total_seconds())) if oldest else 0
    )
    if (event or {}).get("send_alerts") is True:
        summary.update(deliver_conversation_alerts(store, get_signal_store()))
    if settings.eval_auto_delivery and (
        context is None or context.get_remaining_time_in_millis() >= 35_000
    ):
        summary.update(process_auto_delivery(store, limit=1))
    print(json.dumps({"conversation_worker": summary}))
    return summary
