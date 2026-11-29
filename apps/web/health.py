"""What /healthz/ and `manage.py preflight` report: database, worker, freshness per seller."""

from datetime import timedelta

from django.db import connection
from django.db.models import Max
from django.utils import timezone

from apps.catalog.models import Source
from apps.core.cache import worker_heartbeat
from apps.core.enums import SUCCESS_TASK_STATUSES

WORKER_SILENT_MINUTES = 15
SELLER_SILENT_HOURS = 6


def health_report() -> dict:
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except Exception:
        return {"status": "error", "db": False}

    now = timezone.now()
    beat = worker_heartbeat()
    worker_ok = beat is not None and now - beat < timedelta(minutes=WORKER_SILENT_MINUTES)
    sellers = {}
    for source in Source.objects.filter(
        is_active=True, is_reference=False, collected_on_server=True
    ):
        last = source.tasks.filter(status__in=SUCCESS_TASK_STATUSES).aggregate(
            at=Max("finished_at")
        )["at"]
        sellers[source.code] = round((now - last).total_seconds() / 3600, 1) if last else None
    sellers_ok = all(h is not None and h < SELLER_SILENT_HOURS for h in sellers.values())
    return {
        "status": "ok" if worker_ok and sellers_ok else "degraded",
        "db": True,
        "worker_seen_min": round((now - beat).total_seconds() / 60, 1) if beat else None,
        "sellers_last_ok_h": sellers,
    }
