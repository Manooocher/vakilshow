# Images are pinned by digest: a rebuild gets the same bytes (update them on purpose).
FROM ghcr.io/astral-sh/uv:0.11.28@sha256:0f36cb9361a3346885ca3677e3767016687b5a170c1a6b88465ec14aefec90aa AS uv

# pg_dump and pg_restore for backups, the same major version as the database. The build has
# no route to the PostgreSQL apt repository, so the client tools and the libraries they load
# are copied from the database image (both Debian trixie). They stay in /opt/pgclient and are
# loaded only by those tools (LD_LIBRARY_PATH is set for them alone, app/backup/archive.py).
FROM public.ecr.aws/docker/library/postgres:18.7-trixie@sha256:5bf055c7e002b432aea71501b03b09c53097f68e4456a87529efb48637fae579 AS pgclient
RUN set -eu; mkdir -p /out/bin /out/lib; \
    for b in pg_dump pg_restore; do \
      cp /usr/lib/postgresql/18/bin/$b /out/bin/; \
      ldd /usr/lib/postgresql/18/bin/$b | awk '/=> \// {print $3}' | xargs -r -I{} cp -L -n {} /out/lib/; \
    done

FROM public.ecr.aws/docker/library/python:3.14.11-slim-trixie@sha256:f184ac0582d6fbb935f7398493e0e2dc0a378afb0ee0ce9fe9cf42529e419f76 AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_COMPILE_BYTECODE=1 \
    PATH=/opt/venv/bin:$PATH
COPY --from=uv /uv /usr/local/bin/uv
COPY --from=pgclient /out /opt/pgclient
RUN LD_LIBRARY_PATH=/opt/pgclient/lib /opt/pgclient/bin/pg_dump --version
WORKDIR /app

FROM base AS runtime
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --locked --no-dev --no-install-project
COPY alembic.ini ./
COPY migrations ./migrations
COPY samples ./samples
COPY app ./app
RUN useradd --system --uid 10001 --no-create-home appuser \
    && mkdir -p /data/files /data/uploads /data/backups \
    && chown appuser /data/files /data/uploads /data/backups \
    && chmod 0700 /data/uploads /data/backups
USER appuser
CMD ["python", "-m", "app"]

FROM base AS dev
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --locked --no-install-project
