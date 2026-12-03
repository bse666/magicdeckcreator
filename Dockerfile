# syntax=docker/dockerfile:1

FROM node:26-alpine AS frontend
WORKDIR /frontend
COPY frontend/package.json frontend/pnpm-lock.yaml ./
# Node 25+ no longer ships corepack; install the pnpm version pinned in package.json.
RUN npm install -g "pnpm@$(node -p "require('./package.json').packageManager.split('@')[1]")"
RUN pnpm install --frozen-lockfile
COPY frontend/ ./
RUN pnpm build

FROM python:3.15-slim AS backend
RUN pip install --no-cache-dir "uv==0.13.*"
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /app
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

FROM python:3.15-slim AS runtime
# Apply Debian security updates and drop pip, which the app does not need at runtime.
RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/* \
    && python -m pip uninstall -y pip setuptools wheel
ENV PATH="/opt/venv/bin:$PATH"
WORKDIR /app
COPY --from=backend /opt/venv /opt/venv
COPY backend/alembic.ini ./
COPY backend/migrations ./migrations
COPY backend/app ./app
COPY --from=frontend /frontend/dist ./static

ARG APP_VERSION=0.23.1
ENV APP_VERSION=${APP_VERSION}
LABEL org.opencontainers.image.source="https://github.com/bse666/magicdeckcreator" \
      org.opencontainers.image.version="${APP_VERSION}"

# Card image cache: mount a named volume at /data/images (see docker-compose.yml).
# The folder belongs to the app user, so a new volume gets the same owner and
# keeps it across container and image updates (the user id stays 1000).
ENV IMAGE_CACHE_DIR=/data/images HOME=/tmp
RUN groupadd --system --gid 1000 app \
    && useradd --system --uid 1000 --gid 1000 --no-create-home --home-dir /tmp app \
    && mkdir -p /data/images \
    && chown -R 1000:1000 /data
# Numeric ids: the container runtime does not need to look the user up in
# /etc/passwd, which fails on some hosts ("unable to find user app").
USER 1000:1000
EXPOSE 8000
# Apply database migrations, then start the server.
CMD ["sh", "-c", "alembic upgrade head && exec fastapi run app/main.py --host 0.0.0.0 --port 8000"]
