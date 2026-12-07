"""Render background loop: notification outbox every 15 s, plus daily jobs.

Replaces the separate worker container and the host scheduler of the Compose
deployment. Daily jobs run once per local date after DAILY_JOBS_HOUR; the date
is recorded in the shared cache so restarts do not repeat a day's run.
"""

import logging
import os
import signal
import threading

import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.render")
django.setup()

from django.core.cache import cache
from django.core.management import call_command
from django.db import close_old_connections
from django.utils import timezone

from apps.accounts.models import User
from apps.community.jobs import dispatch_deliveries

log = logging.getLogger("render_worker")
stop = threading.Event()
for sig in (signal.SIGTERM, signal.SIGINT):
    signal.signal(sig, lambda *_: stop.set())

HOUR = int(os.getenv("DAILY_JOBS_HOUR", "2"))
BILLING = os.getenv("MAINTENANCE_BILLING", "0") == "1"


def daily_jobs():
    today = timezone.localdate().isoformat()
    if timezone.localtime().hour < HOUR or cache.get("render:daily") == today:
        return
    cache.set("render:daily", today, 3 * 86400)
    call_command("clearsessions")
    if os.getenv("DAILY_MAINTENANCE", "1") != "1":
        return
    # One active administrator per active society drives that society's jobs.
    seen = set()
    for admin in User.objects.filter(
        role="society_admin", is_active=True, society__active=True
    ).order_by("society_id", "id"):
        if admin.society_id in seen:
            continue
        seen.add(admin.society_id)
        try:
            args = ["run_maintenance", "--admin-email", admin.email]
            call_command(*args, *(["--billing"] if BILLING else []))
        except Exception:
            log.exception("Daily maintenance failed for society %s", admin.society_id)


while not stop.is_set():
    try:
        close_old_connections()
        dispatch_deliveries(100)
        daily_jobs()
    except Exception:
        log.exception("Background job failed; retrying on the next poll.")
    finally:
        close_old_connections()
    stop.wait(15)
