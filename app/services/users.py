import logging
import re

from sqlalchemy.ext.asyncio import AsyncSession

from app.logging import log_event
from app.models import User
from app.repositories import users as repo

logger = logging.getLogger(__name__)

# Deep-link sources such as tg_channel or ig_bio. Anything else is recorded as "invalid"
# and its value is discarded, so a crafted link cannot plant personal data in the database.
SOURCE_PATTERN = re.compile(r"[a-z][a-z0-9_]{0,31}")
INVALID_SOURCE = "invalid"


def parse_source(start_args: str | None) -> str | None:
    if not start_args:
        return None
    return start_args if SOURCE_PATTERN.fullmatch(start_args) else INVALID_SOURCE


async def ensure_user(session: AsyncSession, telegram_user_id: int) -> User:
    user = await repo.touch(session, telegram_user_id)
    await session.commit()
    return user


async def record_start(session: AsyncSession, user: User, start_args: str | None) -> None:
    source = parse_source(start_args)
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
