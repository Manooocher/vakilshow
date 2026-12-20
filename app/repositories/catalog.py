from collections.abc import Sequence

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import FileDelivery, FreeFile

LIST_LIMIT = 20


async def list_active(session: AsyncSession) -> Sequence[FreeFile]:
    stmt = (
        select(FreeFile)
        .where(FreeFile.is_active.is_(True))
        .order_by(FreeFile.sort_order, FreeFile.id)
        .limit(LIST_LIMIT)
    )
    return (await session.scalars(stmt)).all()


async def get_active(session: AsyncSession, file_id: int) -> FreeFile | None:
    stmt = select(FreeFile).where(FreeFile.id == file_id, FreeFile.is_active.is_(True))
    return (await session.scalars(stmt)).first()


async def get_by_code(session: AsyncSession, code: str) -> FreeFile | None:
    return (await session.scalars(select(FreeFile).where(FreeFile.code == code))).first()


async def count_active_samples(session: AsyncSession) -> int:
    stmt = select(func.count()).where(FreeFile.is_active.is_(True), FreeFile.is_sample.is_(True))
    return int((await session.scalar(stmt)) or 0)


async def delivery_exists(session: AsyncSession, user_id: int, key: str) -> bool:
    stmt = select(FileDelivery.id).where(
        FileDelivery.user_id == user_id, FileDelivery.idempotency_key == key
    )
    return (await session.scalars(stmt)).first() is not None


async def create_delivery(
    session: AsyncSession, user_id: int, file_id: int, key: str
) -> int | None:
    """Insert a pending delivery. Returns None if this key was already used (double tap)."""
    stmt = (
        insert(FileDelivery)
        .values(user_id=user_id, free_file_id=file_id, idempotency_key=key)
        .on_conflict_do_nothing(index_elements=["user_id", "idempotency_key"])
        .returning(FileDelivery.id)
    )
    return (await session.scalars(stmt)).first()


async def finish_delivery(session: AsyncSession, delivery_id: int, ok: bool) -> None:
    values: dict[str, object] = {"status": "sent" if ok else "failed"}
    if ok:
        values["sent_at"] = func.now()
    await session.execute(update(FileDelivery).where(FileDelivery.id == delivery_id).values(values))


async def cache_telegram_file_id(
    session: AsyncSession, file_id: int, telegram_file_id: str
) -> None:
    await session.execute(
        update(FreeFile)
        .where(FreeFile.id == file_id, FreeFile.telegram_file_id.is_(None))
        .values(telegram_file_id=telegram_file_id)
    )
