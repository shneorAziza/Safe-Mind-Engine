import json
from datetime import UTC, datetime, timedelta

from safe_mind.core.config import settings
from safe_mind.integrations.whatsapp import send_app_offline_whatsapp_alert
from safe_mind.storage.factory import get_signal_store
from safe_mind.storage.mongo_store import MongoSignalStore

APP_OFFLINE_AFTER = timedelta(hours=24)
APP_ALERT_CLAIM_TIMEOUT = timedelta(minutes=30)
MAX_ALERTS_PER_RUN = 10


def handler(event, context):
    del event, context
    if not (
        settings.whatsapp_app_offline_template_name
        and settings.whatsapp_access_token
        and settings.whatsapp_phone_number_id
    ):
        raise RuntimeError("App offline alerts require a WhatsApp template and sender configuration.")
    store = get_signal_store()
    if not isinstance(store, MongoSignalStore):
        raise RuntimeError("App offline alert delivery requires MongoDB.")

    now = datetime.now(UTC)
    summary = {
        "accepted": 0,
        "review": store.review_stale_app_offline_alerts(now - APP_ALERT_CLAIM_TIMEOUT),
    }
    for _ in range(MAX_ALERTS_PER_RUN):
        claim = store.claim_app_offline_alert(now - APP_OFFLINE_AFTER)
        if claim is None:
            break
        result = send_app_offline_whatsapp_alert(claim["parent_phone"])
        message_id = result.message_id if result.sent else None
        store.finish_app_offline_alert(claim, message_id)
        summary["accepted" if message_id else "review"] += 1
    print(json.dumps({"app_ping_worker": summary}))
    return summary
