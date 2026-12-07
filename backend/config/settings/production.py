from .base import *

DEBUG = False
if len(SECRET_KEY) < 50:
    raise RuntimeError("Production SECRET_KEY must contain at least 50 characters")
SECURE_SSL_REDIRECT = True
SECURE_REDIRECT_EXEMPT = [r"^api/health/$"]
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"
    },
}

# Trust the authenticated Next.js proxy; keep Gunicorn on a private network.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

REQUIRE_PROXY = True
if DATABASES["default"]["ENGINE"] not in (
    "django.db.backends.mysql",
    "django.db.backends.postgresql",
):
    raise RuntimeError("Production requires DB_ENGINE=mysql or postgresql.")
if not os.getenv("REDIS_URL"):
    raise RuntimeError("Production requires REDIS_URL for shared throttling.")
if not PUBLIC_ORIGIN.startswith("https://"):
    raise RuntimeError("Production requires an HTTPS PUBLIC_ORIGIN.")
if "*" in ALLOWED_HOSTS:
    raise RuntimeError("Use explicit ALLOWED_HOSTS.")
if len(PROXY_SECRET) < 32:
    raise RuntimeError(
        "Production requires a shared PROXY_SECRET of at least 32 characters."
    )
