"""Supervised outbox worker. Row locks serialize sends; SMTP is at-least-once."""

import logging
import os
import signal
import threading
import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.production")
django.setup()
from django.db import close_old_connections
from apps.community.jobs import dispatch_deliveries

stop = threading.Event()
for sig in (signal.SIGTERM, signal.SIGINT):
    signal.signal(sig, lambda *_: stop.set())
while not stop.is_set():
    try:
        close_old_connections()
        dispatch_deliveries(100)
    except Exception:
        logging.exception("Notification delivery failed; retrying on the next poll.")
    finally:
        close_old_connections()
    stop.wait(15)
