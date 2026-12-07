"""Render.com single-container settings.

Layout inside the container: Next.js listens publicly on $PORT and proxies
/api/* to Gunicorn on 127.0.0.1:8000 with the shared PROXY_SECRET. All of
production.py's safety checks (MySQL, Redis, HTTPS origin, proxy secret) apply.
"""

import os

from .production import *  # noqa: F401,F403

# Keep Gunicorn's 4 threads + the worker within the free plan's connection limits.
DATABASES["default"]["CONN_MAX_AGE"] = 30

# Managed MySQL (Aiven) is reached over the internet: always encrypt, and verify
# the server certificate when its CA is supplied (DB_CA_CERT, written by the
# entrypoint to DB_SSL_CA).
_ca = os.getenv("DB_SSL_CA", "")
if _ca and os.path.exists(_ca):
    DATABASES["default"]["OPTIONS"]["ssl"] = {"ca": _ca}
    DATABASES["default"]["OPTIONS"]["ssl_mode"] = "VERIFY_CA"
else:
    DATABASES["default"]["OPTIONS"]["ssl_mode"] = "REQUIRED"

# The container disk is wiped on every restart and deploy, so uploaded files go
# to a private S3-compatible bucket (Supabase Storage). Downloads still pass
# through Django's permission checks: the app streams them with file.open().
if os.getenv("S3_BUCKET"):
    STORAGES["default"] = {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {
            "bucket_name": os.environ["S3_BUCKET"],
            "endpoint_url": os.environ["S3_ENDPOINT_URL"],
            "region_name": os.getenv("S3_REGION", "us-east-1"),
            "access_key": os.environ["S3_ACCESS_KEY_ID"],
            "secret_key": os.environ["S3_SECRET_ACCESS_KEY"],
            "default_acl": None,
            "file_overwrite": False,
            "querystring_auth": True,
            "addressing_style": "path",
            "signature_version": "s3v4",
        },
    }
elif os.getenv("ALLOW_EPHEMERAL_MEDIA") != "1":
    raise RuntimeError(
        "Set S3_BUCKET and the other S3_* variables; Render's disk is wiped on "
        "restart. (ALLOW_EPHEMERAL_MEDIA=1 skips this check for testing only.)"
    )

# Send real mail once an SMTP host is configured; otherwise mail goes to the log.
if os.getenv("EMAIL_HOST"):
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
