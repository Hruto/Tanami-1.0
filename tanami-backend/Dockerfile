# syntax=docker/dockerfile:1
FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

FROM base AS deps

# Only the dependency list, so a code change does not download everything again.
COPY pyproject.toml ./
RUN python -c "import tomllib; print(*tomllib.load(open('pyproject.toml', 'rb'))['project']['dependencies'], sep='\n')" > requirements.txt \
    && python -m venv /opt/venv \
    && /opt/venv/bin/pip install -r requirements.txt

# --------------------------------------------------------------------------- #
# backup - client tools of the same major version as the server
# --------------------------------------------------------------------------- #
FROM postgres:16-alpine AS backup

RUN apk add --no-cache python3
COPY scripts/db_backup.py /usr/local/bin/db_backup.py
WORKDIR /
ENTRYPOINT ["python3", "/usr/local/bin/db_backup.py", "--dir", "/backups"]
CMD ["backup"]

# --------------------------------------------------------------------------- #
# runtime
# --------------------------------------------------------------------------- #
FROM base AS runtime

RUN groupadd --system --gid 1001 tanami \
    && useradd --system --uid 1001 --gid tanami --create-home tanami

COPY --from=deps /opt/venv /opt/venv
COPY alembic.ini ./
COPY app ./app
COPY migrations ./migrations

# uvicorn reads WEB_CONCURRENCY. The metrics folder lets /metrics add up all
# workers (app/core/metrics.py); it must be empty at every start.
ENV PATH="/opt/venv/bin:$PATH" \
    TANAMI_APP_ENV=production \
    WEB_CONCURRENCY=4 \
    PROMETHEUS_MULTIPROC_DIR=/tmp/metrics

USER tanami

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import urllib.request as r; r.urlopen('http://127.0.0.1:8000/readyz', timeout=4)"]

CMD ["sh", "-c", "rm -rf \"$PROMETHEUS_MULTIPROC_DIR\" && mkdir -p \"$PROMETHEUS_MULTIPROC_DIR\" && exec uvicorn app.asgi:app --host 0.0.0.0 --port 8000 --no-server-header"]
