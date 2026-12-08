"""PythonAnywhere (free plan) settings: one Django web app, no Node.js, no Redis.

Django serves the statically exported frontend (frontend/out, built with
STATIC_EXPORT=1) and the API on the same origin; see apps/core/static_site.py.
Database: SQLite at database/local.sqlite3 by default (new free accounts have no
MySQL); set DB_ENGINE=mysql with DB_* variables on accounts that do. Cache and
sessions use the database. Values come from backend/.env, written by
scripts/configure_pythonanywhere.py.
"""

import mimetypes
import os

from .base import *  # noqa: F401,F403

DEBUG = False
if len(SECRET_KEY) < 50:
    raise RuntimeError("SECRET_KEY must contain at least 50 characters")
if not PUBLIC_ORIGIN.startswith("https://"):
    raise RuntimeError("PUBLIC_ORIGIN must be the https:// address of the site.")
if "*" in ALLOWED_HOSTS:
    raise RuntimeError("Use explicit ALLOWED_HOSTS.")

SPA_ROOT = os.getenv("SPA_ROOT", str(PROJECT_DIR / "frontend" / "out"))
if not os.path.isfile(os.path.join(SPA_ROOT, "index.html")):
    raise RuntimeError("Frontend build missing: " + SPA_ROOT + "/index.html")

# PythonAnywhere's front end terminates TLS ("Force HTTPS" must be on in the Web
# tab) and passes the visitor's address in X-Real-IP.
EDGE_FORCES_HTTPS = os.getenv("EDGE_FORCES_HTTPS", "1") == "1"
EDGE_REAL_IP_HEADER = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = EDGE_FORCES_HTTPS
SECURE_HSTS_SECONDS = 31536000 if EDGE_FORCES_HTTPS else 0

MIDDLEWARE = [
    "apps.core.static_site.SecurityHeadersMiddleware",
    "apps.core.middleware.ProxyBoundaryMiddleware",
    "apps.core.static_site.EdgeMiddleware",
    "apps.core.static_site.ApiPathMiddleware",
    "apps.core.static_site.SpaRedirectMiddleware",
] + MIDDLEWARE[1:]

mimetypes.add_type("application/manifest+json", ".webmanifest")
WHITENOISE_MIMETYPES = {".webmanifest": "application/manifest+json"}

# WhiteNoise serves the exported files (/_next/..., icons, manifest, sw.js).
WHITENOISE_ROOT = SPA_ROOT
WHITENOISE_IMMUTABLE_FILE_TEST = lambda path, url: url.startswith("/_next/static/")  # noqa: E731
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}

if DATABASES["default"]["ENGINE"].endswith("mysql"):
    # PythonAnywhere closes idle MySQL connections after 5 minutes.
    DATABASES["default"]["CONN_MAX_AGE"] = 280

if os.getenv("EMAIL_HOST"):
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
