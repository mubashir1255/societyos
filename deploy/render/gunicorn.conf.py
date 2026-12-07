import os

# Private: only the Next.js server in the same container talks to Django.
bind = "127.0.0.1:8000"
# One process with threads keeps memory inside the free plan's 512 MB.
workers = int(os.environ.get("WEB_CONCURRENCY", "1"))
worker_class = "gthread"
threads = int(os.environ.get("GUNICORN_THREADS", "4"))
timeout = 60
graceful_timeout = 20
max_requests = 1000
max_requests_jitter = 100
forwarded_allow_ips = ""
errorlog = "-"
accesslog = None
capture_output = True
