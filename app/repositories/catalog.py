from collections.abc import Sequence

from sqlalchemy import func, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import FileDelivery, FreeFile

LIST_LIMIT = 20
# A pending delivery older than this is treated as abandoned (the process died mid-send).
STALE_PENDING = text("now() - interval '2 minutes'")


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


async def active_texts(session: AsyncSession) -> list[tuple[str, str]]:
    stmt = select(FreeFile.title, FreeFile.description).where(FreeFile.is_active.is_(True))
    return [(title, description) for title, description in (await session.execute(stmt)).all()]


async def reserve_delivery(
    session: AsyncSession, user_id: int, file_id: int, key: str
) -> int | None:
    """Reserve a delivery for (user, key).

    Returns None while the same key is being sent or has been sent (a double tap).
    A failed or abandoned attempt with the same key may be retried.
    """
    base = insert(FileDelivery).values(user_id=user_id, free_file_id=file_id, idempotency_key=key)
    stmt = base.on_conflict_do_update(
        index_elements=["user_id", "idempotency_key"],
        set_={"status": "pending", "created_at": func.now(), "sent_at": None},
        where=(FileDelivery.status == "failed")
        | ((FileDelivery.status == "pending") & (FileDelivery.created_at < STALE_PENDING)),
    ).returning(FileDelivery.id)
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


async def clear_telegram_file_id(session: AsyncSession, file_id: int) -> None:
    await session.execute(
        update(FreeFile).where(FreeFile.id == file_id).values(telegram_file_id=None)
    )
