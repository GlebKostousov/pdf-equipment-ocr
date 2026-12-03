# syntax=docker/dockerfile:1

FROM node:24.22.1-bookworm-slim@sha256:be8204d4bd327363357f532187b752ff62759c31bedf98e9e18fc08c9cbd605c AS frontend
WORKDIR /frontend
RUN npm install --global pnpm@11.8.0
COPY frontend/package.json frontend/pnpm-lock.yaml frontend/pnpm-workspace.yaml ./
COPY frontend/scripts/codegen/package.json ./scripts/codegen/package.json
RUN --mount=type=cache,target=/pnpm/store pnpm install --frozen-lockfile --store-dir=/pnpm/store
COPY frontend/ ./
RUN pnpm build

FROM ghcr.io/astral-sh/uv:0.13.5@sha256:32a7bb39b496babbd997b0a39a4d66c126bdaf5661b302bf6f06abda8deca6ff AS uv_binary
FROM python:3.13-slim-trixie@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7 AS python_base

FROM python_base AS dependencies
COPY --from=uv_binary /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-dev --no-install-project

# Один образ приложения, команды ролей задаёт Compose.
FROM python_base AS runtime
RUN apt-get update \
    && apt-get install -y --no-install-recommends libzstd1 \
    && rm -rf /var/lib/apt/lists/* \
    && python -m pip uninstall --yes pip \
    && groupadd --gid 10001 ocr \
    && useradd --uid 10001 --gid ocr --no-create-home --shell /usr/sbin/nologin ocr \
    && install -d -o ocr -g ocr -m 0750 /var/lib/ocr/jobs

WORKDIR /app
COPY --from=dependencies /app/.venv .venv
COPY --from=frontend /frontend/build frontend/build
COPY ocr_primitives.py luna_ocr.py equipment_fields.py LUNA-SINGLE-PASS-PROMPT.txt alembic.ini ./
COPY ocr_web/ ocr_web/
COPY migrations/ migrations/

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    OCR_DATA_DIR=/var/lib/ocr/jobs
USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "ocr_web.service:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
