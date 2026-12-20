from datetime import datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ServiceHeartbeat


async def get(session: AsyncSession, name: str) -> ServiceHeartbeat | None:
    return await session.get(ServiceHeartbeat, name, populate_existing=True)


async def start(session: AsyncSession, name: str, now: datetime) -> None:
    stmt = insert(ServiceHeartbeat).values(name=name, started_at=now, last_beat_at=now)
    stmt = stmt.on_conflict_do_update(
        index_elements=[ServiceHeartbeat.name],
        set_={"started_at": now, "last_beat_at": now, "last_telegram_ok_at": None},
    )
    await session.execute(stmt)


async def beat(session: AsyncSession, name: str, now: datetime, telegram_ok: bool) -> None:
    values: dict[str, object] = {"last_beat_at": now}
    if telegram_ok:
        values["last_telegram_ok_at"] = now
    stmt = insert(ServiceHeartbeat).values(name=name, started_at=now, **values)
    stmt = stmt.on_conflict_do_update(index_elements=[ServiceHeartbeat.name], set_=values)
    await session.execute(stmt)


async def last_beat(session: AsyncSession, name: str) -> datetime | None:
    stmt = select(ServiceHeartbeat.last_beat_at).where(ServiceHeartbeat.name == name)
    return (await session.scalars(stmt)).first()
