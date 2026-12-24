import asyncio

from alembic import context
from sqlalchemy.engine import Connection

from app.config import CoreSettings, load
from app.db import create_engine
from app.models import Base

target_metadata = Base.metadata


def _run(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


async def _run_online() -> None:
    # load() names a bad variable without its value; CoreSettings() would print it.
    engine = create_engine(load(CoreSettings))
    async with engine.connect() as connection:
        await connection.run_sync(_run)
    await engine.dispose()


def run() -> None:
    connection = context.config.attributes.get("connection")
    if connection is not None:  # provided by tests
        _run(connection)
    else:
        asyncio.run(_run_online())


if context.is_offline_mode():
    raise SystemExit("Offline migrations are not supported.")
run()
