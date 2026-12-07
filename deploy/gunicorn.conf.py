import os

bind = "0.0.0.0:8000"
workers = int(os.environ.get("WEB_CONCURRENCY", "3"))
worker_class = "gthread"
threads = 2
timeout = 60
graceful_timeout = 30
max_requests = 1500
max_requests_jitter = 200
# TLS/IP trust is handled by our authenticated proxy middleware.
forwarded_allow_ips = ""
errorlog = "-"
accesslog = None
capture_output = True
