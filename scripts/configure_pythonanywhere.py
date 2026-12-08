"""Write backend/.env for PythonAnywhere with fresh secrets. Never overwrites it.

Usage (in a PythonAnywhere Bash console, from the project folder):
    python3 scripts/configure_pythonanywhere.py --domain USERNAME.pythonanywhere.com
"""

import argparse
import re
import secrets
from pathlib import Path

p = argparse.ArgumentParser()
p.add_argument("--domain", required=True)
args = p.parse_args()
domain = args.domain.lower().strip()
if not re.fullmatch(r"[a-z0-9-]+\.(eu\.)?pythonanywhere\.com|[a-z0-9.-]+\.[a-z]{2,}", domain):
    p.error("Give the site's host name only, e.g. alice.pythonanywhere.com")
root = Path(__file__).resolve().parents[1]
target = root / "backend/.env"
if target.exists():
    raise SystemExit("backend/.env already exists. Kept unchanged.")
values = {
    "SECRET_KEY": secrets.token_urlsafe(64),
    "DB_ENGINE": "sqlite",
    "ALLOWED_HOSTS": domain,
    "PUBLIC_ORIGIN": "https://" + domain,
    "TIME_ZONE": "Asia/Karachi",
    "EMAIL_BACKEND": "django.core.mail.backends.console.EmailBackend",
    "EMAIL_NOTIFICATIONS": "0",
    "DEFAULT_FROM_EMAIL": "noreply@" + domain,
}
target.write_text("".join(f"{k}={v}\n" for k, v in values.items()), encoding="utf-8")
target.chmod(0o600)
print("Created backend/.env for https://" + domain)
