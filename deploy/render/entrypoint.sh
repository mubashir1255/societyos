#!/bin/sh
# Starts Gunicorn (private), the background worker and Next.js (public on $PORT).
# If any of them exits, the container exits so Render restarts it.
set -eu

# Render sets RENDER_EXTERNAL_HOSTNAME (e.g. societyos.onrender.com).
HOST="${RENDER_EXTERNAL_HOSTNAME:-localhost}"
export PUBLIC_ORIGIN="${PUBLIC_ORIGIN:-https://$HOST}"
export ALLOWED_HOSTS="${ALLOWED_HOSTS:-127.0.0.1,localhost,$HOST}"
export ALLOWED_ORIGINS="${ALLOWED_ORIGINS:-$PUBLIC_ORIGIN}"
export DB_ENGINE="${DB_ENGINE:-postgresql}"

# Derive long secrets from one generated seed unless they were set explicitly.
: "${APP_SECRET_SEED:?Set APP_SECRET_SEED (render.yaml generates it)}"
export SECRET_KEY="${SECRET_KEY:-$(printf 'django:%s' "$APP_SECRET_SEED" | sha512sum | cut -c1-96)}"
export PROXY_SECRET="${PROXY_SECRET:-$(printf 'proxy:%s' "$APP_SECRET_SEED" | sha256sum | cut -c1-64)}"

# Optional database CA certificate supplied as PEM text.
if [ -n "${DB_CA_CERT:-}" ]; then
  printf '%s\n' "$DB_CA_CERT" > /tmp/db-ca.pem
  export DB_SSL_CA=/tmp/db-ca.pem
fi

cd /app/backend
python manage.py migrate --noinput
python manage.py bootstrap_accounts

gunicorn config.wsgi:application --config /app/deploy/gunicorn.conf.py &
GUNICORN=$!
python -m apps.core.render_worker &
WORKER=$!
cd /app/frontend
BACKEND_ORIGIN=http://127.0.0.1:8000 HOSTNAME=0.0.0.0 PORT="${PORT:-10000}" node server.js &
NEXT=$!

trap 'kill -TERM $GUNICORN $WORKER $NEXT 2>/dev/null' TERM INT
# Exit as soon as any child stops (POSIX sh has no `wait -n`).
while kill -0 $GUNICORN 2>/dev/null && kill -0 $WORKER 2>/dev/null && kill -0 $NEXT 2>/dev/null; do
  sleep 2
done
echo "A process stopped; shutting down so Render restarts the service." >&2
kill -TERM $GUNICORN $WORKER $NEXT 2>/dev/null || true
wait || true
exit 1
