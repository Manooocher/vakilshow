from sqlalchemy import func, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ReferralEvent, User


async def touch(session: AsyncSession, telegram_user_id: int) -> User:
    """Create the user on first contact, otherwise refresh last_seen_at. Safe to repeat."""
    stmt = (
        insert(User)
        .values(telegram_user_id=telegram_user_id)
        .on_conflict_do_update(
            index_elements=[User.telegram_user_id], set_={"last_seen_at": func.now()}
        )
        .returning(User)
    )
    return (await session.scalars(stmt)).one()


async def set_status(session: AsyncSession, user_id: int, status: str) -> None:
    await session.execute(update(User).where(User.id == user_id).values(status=status))


async def add_referral(session: AsyncSession, user_id: int, source_code: str) -> bool:
    """Record entry through a source once per (user, source). Returns True if new."""
    stmt = (
        insert(ReferralEvent)
        .values(user_id=user_id, source_code=source_code)
        .on_conflict_do_nothing(index_elements=["user_id", "source_code"])
        .returning(ReferralEvent.id)
    )
    inserted = (await session.scalars(stmt)).first() is not None
    await session.execute(
        update(User)
        .where(User.id == user_id, User.first_source_code.is_(None))
        .values(first_source_code=source_code)
    )
    return inserted
