import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.logging import log_event
from app.models import User
from app.repositories import users as repo

logger = logging.getLogger(__name__)

# Deep-link sources come from a fixed list (REFERRAL_SOURCES). Anything else is recorded as
# "other" and its value is discarded, so a crafted link cannot put a name or phone number
# into the database or the logs.
OTHER_SOURCE = "other"


def parse_source(start_args: str | None, allowed: frozenset[str]) -> str | None:
    if not start_args:
        return None
    return start_args if start_args in allowed else OTHER_SOURCE


async def ensure_user(session: AsyncSession, telegram_user_id: int) -> User:
    user = await repo.touch(session, telegram_user_id)
    await session.commit()
    return user


async def record_start(
    session: AsyncSession, user: User, start_args: str | None, allowed: frozenset[str]
) -> None:
    source = parse_source(start_args, allowed)
    if user.status != "active":
        await repo.set_status(session, user.id, "active")
    new_source = False
    if source is not None:
        new_source = await repo.add_referral(session, user.id, source)
    await session.commit()
    log_event(logger, "user.started", user_id=user.id, source=source, new_source=new_source)


async def set_blocked(session: AsyncSession, user: User, blocked: bool) -> None:
    await repo.set_status(session, user.id, "blocked_bot" if blocked else "active")
    await session.commit()
    log_event(logger, "user.blocked_bot" if blocked else "user.unblocked_bot", user_id=user.id)
