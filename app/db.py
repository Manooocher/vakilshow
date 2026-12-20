from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.config import CoreSettings


def create_engine(settings: CoreSettings) -> AsyncEngine:
    return create_async_engine(
        settings.database_url(), pool_size=5, max_overflow=5, pool_pre_ping=True
    )


def create_sessionmaker(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)
