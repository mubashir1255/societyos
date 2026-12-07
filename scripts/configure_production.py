"""Generate server-only production settings; never overwrites an existing file."""

import argparse, re, secrets
from pathlib import Path

p = argparse.ArgumentParser()
p.add_argument("--domain", required=True)
args = p.parse_args()
domain = args.domain.lower()
if not re.fullmatch(
    r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", domain
):
    p.error(
        "Supply a public hostname without scheme or path, e.g. community.example.com"
    )
r = Path(__file__).resolve().parents[1]
target = r / "deploy/.env"
if target.exists():
    raise SystemExit(
        "deploy/.env already exists. Preserved; edit it manually if necessary."
    )
values = {
    "DOMAIN": domain,
    "PUBLIC_ORIGIN": "https://" + domain,
    "ALLOWED_HOSTS": "backend,127.0.0.1," + domain,
    "SECRET_KEY": secrets.token_urlsafe(64),
    "PROXY_SECRET": secrets.token_urlsafe(48),
    "DB_PASSWORD": secrets.token_urlsafe(32),
    "MYSQL_ROOT_PASSWORD": secrets.token_urlsafe(48),
    "REDIS_URL": "redis://redis:6379/0",
    "TIME_ZONE": "Asia/Karachi",
    "EMAIL_BACKEND": "django.core.mail.backends.smtp.EmailBackend",
    "EMAIL_HOST": "",
    "EMAIL_PORT": "587",
    "EMAIL_HOST_USER": "",
    "EMAIL_HOST_PASSWORD": "",
    "EMAIL_NOTIFICATIONS": "0",
    "DEFAULT_FROM_EMAIL": "noreply@" + domain,
    "WEB_CONCURRENCY": "3",
}
target.write_text("".join(f"{k}={v}\n" for k, v in values.items()), encoding="utf-8")
target.chmod(0o600)
(r / "deploy/tls").mkdir(exist_ok=True)
print(
    "Created deploy/.env. Configure SMTP and TLS certificates before starting production. Read docs/DEPLOYMENT.md."
)
