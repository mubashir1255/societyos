FROM python:3.12-slim AS build
ENV PIP_DISABLE_PIP_VERSION_CHECK=1
RUN apt-get update && apt-get install -y --no-install-recommends build-essential pkg-config default-libmysqlclient-dev && rm -rf /var/lib/apt/lists/*
WORKDIR /build
COPY backend/requirements*.txt ./
RUN pip wheel --wheel-dir /wheels -r requirements-production.txt
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DJANGO_SETTINGS_MODULE=config.settings.production
RUN apt-get update && apt-get install -y --no-install-recommends libmariadb3 && rm -rf /var/lib/apt/lists/* && useradd --uid 10001 --create-home app
COPY --from=build /wheels /wheels
RUN pip install --no-cache-dir /wheels/* && rm -rf /wheels
WORKDIR /app/backend
COPY --chown=app:app backend/ ./
COPY --chown=app:app deploy/gunicorn.conf.py /app/gunicorn.conf.py
RUN mkdir -p /app/database/private_media /app/backend/staticfiles && chown -R app:app /app/database /app/backend/staticfiles
USER app
EXPOSE 8000
CMD ["gunicorn", "config.wsgi:application", "--config", "/app/gunicorn.conf.py"]
