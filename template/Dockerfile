# =============================================================================
# Production image for CapRover (Docker Swarm).
#
# One image serves two CapRover apps, chosen at runtime by APP_ROLE:
#   web     gunicorn on :8000 (default)
#   worker  `manage.py db_worker` (django.tasks queue in PostgreSQL)
#
# CapRover builds this image on the server from the tar sent by ./deploy.
# Secrets (SECRET_KEY, DB_*, ...) are never baked in: they are injected by
# CapRover at runtime (App Configs > Environment Variables).
# =============================================================================

# --- Front end: Vite build of static_src/ (docs/frontend.md) -----------------
# Only its output reaches the final image: hashed files plus the manifest,
# without source maps. The TypeScript sources and node_modules stay here.
FROM node:22-slim AS frontend
WORKDIR /build/static_src
COPY static_src/package.json static_src/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY static_src/ ./
COPY templates/ /build/templates/
RUN npm run build

FROM python:3.13-slim

# uv from its official image. Pin a tag (e.g. ghcr.io/astral-sh/uv:0.9) for
# fully reproducible builds; it must be at least the uv that wrote uv.lock.
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_NO_CACHE=1 \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH" \
    DJANGO_SETTINGS_MODULE=config.settings.prod

ARG COMMIT_ID=unknown
ENV COMMIT_ID=${COMMIT_ID}

# curl is used by HEALTHCHECK (healthcheck.sh). Nothing else is needed: Node
# only runs in the frontend stage, and no system libraries for PDFs or images.
RUN apt-get update \
 && apt-get install -y --no-install-recommends curl \
 && rm -rf /var/lib/apt/lists/* \
 && groupadd --system app \
 && useradd --system --gid app --home-dir /app --shell /usr/sbin/nologin app

WORKDIR /app

# Dependencies first (cached while pyproject.toml and uv.lock do not change).
# Local path dependencies, if any, are installed with the code below.
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev --no-install-project --no-install-local

# Application code (.dockerignore keeps .git, .venv, .env* and caches out).
# The TypeScript sources are removed: the image only needs the build.
COPY . /app
COPY --from=frontend /build/static_build /app/static_build
RUN rm -rf /app/static_src && uv sync --frozen --no-dev

# collectstatic AT BUILD TIME, so a new container serves static files the
# moment it starts. The dummy values exist only in this RUN (not in the
# image): prod.py requires them at import time, but collectstatic never
# connects to the database nor decrypts anything. APP_FIELD_ENCRYPTION_KEY,
# APP_VAULT_MASTER_KEY and APP_PII_INDEX_PEPPER are format-valid keys made of
# zero bytes, never used at runtime.
RUN SECRET_KEY=build-only-not-used-at-runtime \
    APP_BASE_DOMAIN=build.invalid \
    APP_FIELD_ENCRYPTION_KEY=AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA= \
    APP_VAULT_MASTER_KEY=AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA= \
    APP_PII_INDEX_PEPPER=AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA= \
    DB_NAME=build DB_USER=build DB_PASSWORD=build DB_HOST=build DB_PORT=5432 \
    python manage.py collectstatic --noinput \
 && mkdir -p /app/media \
 && chown app:app /app/media \
 && chmod +x /app/entrypoint.sh /app/healthcheck.sh

USER app

EXPOSE 8000

# Per role (see healthcheck.sh): web asks /healthz/, worker checks that PID 1
# is db_worker. start-period covers migrations and boot.
HEALTHCHECK --interval=15s --timeout=5s --start-period=60s --retries=3 \
  CMD ["/app/healthcheck.sh"]

ENTRYPOINT ["/app/entrypoint.sh"]
