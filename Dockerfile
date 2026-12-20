FROM ghcr.io/astral-sh/uv:0.11.28 AS uv

FROM public.ecr.aws/docker/library/python:3.14.11-slim-trixie AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_COMPILE_BYTECODE=1 \
    PATH=/opt/venv/bin:$PATH
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app

FROM base AS runtime
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --locked --no-dev --no-install-project
COPY alembic.ini ./
COPY migrations ./migrations
COPY samples ./samples
COPY app ./app
RUN useradd --system --uid 10001 --no-create-home appuser \
    && mkdir -p /data/files /data/uploads \
    && chown appuser /data/files /data/uploads
USER appuser
CMD ["python", "-m", "app"]

FROM base AS dev
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --locked --no-install-project
