# Single container for Render's free plan: Next.js (public, $PORT) + Gunicorn
# (127.0.0.1:8000) + background worker. Build from the repository root.
FROM node:24-bookworm-slim AS frontend
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1
COPY frontend/package*.json ./
RUN npm ci --no-fund --no-audit
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-bookworm AS wheels
ENV PIP_DISABLE_PIP_VERSION_CHECK=1
RUN apt-get update && apt-get install -y --no-install-recommends build-essential pkg-config default-libmysqlclient-dev && rm -rf /var/lib/apt/lists/*
WORKDIR /build
COPY backend/requirements*.txt ./
RUN pip wheel --wheel-dir /wheels -r requirements-render.txt

FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    DJANGO_SETTINGS_MODULE=config.settings.render \
    NODE_ENV=production NEXT_TELEMETRY_DISABLED=1
RUN apt-get update && apt-get install -y --no-install-recommends libmariadb3 libstdc++6 ca-certificates \
    && rm -rf /var/lib/apt/lists/* && useradd --uid 10001 --create-home app
COPY --from=frontend /usr/local/bin/node /usr/local/bin/node
COPY --from=wheels /wheels /wheels
RUN pip install --no-cache-dir /wheels/* && rm -rf /wheels
WORKDIR /app
COPY --chown=app:app backend/ ./backend/
COPY --from=frontend --chown=app:app /app/.next/standalone ./frontend/
COPY --from=frontend --chown=app:app /app/.next/static ./frontend/.next/static
COPY --from=frontend --chown=app:app /app/public ./frontend/public
COPY --chown=app:app deploy/render/gunicorn.conf.py deploy/render/entrypoint.sh ./deploy/
# collectstatic only needs settings to import; throwaway values satisfy the checks.
RUN cd backend && SECRET_KEY=$(python -c 'print("x"*64)') PROXY_SECRET=$(python -c 'print("x"*40)') \
    DB_ENGINE=mysql REDIS_URL=redis://build PUBLIC_ORIGIN=https://build.invalid ALLOWED_HOSTS=build \
    ALLOW_EPHEMERAL_MEDIA=1 python manage.py collectstatic --noinput \
    && chown -R app:app /app/backend/staticfiles && chmod +x /app/deploy/entrypoint.sh
USER app
EXPOSE 10000
CMD ["/app/deploy/entrypoint.sh"]
