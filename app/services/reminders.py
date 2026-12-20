"""Notices to the OWNER that no user action triggers: a lawyer's licence is about to expire,
and the bot was down (docs/ux/flows.md, برش ۴, «اعلان‌های مالک»)."""

import logging
from datetime import datetime, timedelta

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.logging import log_event
from app.models import ProviderLicence
from app.persian import tehran_today
from app.repositories import staff as staff_repo
from app.services import notifications

logger = logging.getLogger(__name__)

# Days before the end of a verified licence when the OWNER is told; each one once.
LICENCE_THRESHOLDS = (30, 7)
DOWN_NOTICE_AFTER = timedelta(minutes=10)


async def licence_reminders(session: AsyncSession, now: datetime) -> int:
    """Queue a reminder for each verified licence that has crossed a threshold. The key holds
    the licence, its end date and the threshold, so each is sent once. Returns how many were
    queued (repeats count as queued; the outbox drops them)."""
    owner = await staff_repo.active_owner(session)
    if owner is None:
        await session.commit()
        return 0
    today = tehran_today(now)
    renewed = aliased(ProviderLicence)
    stmt = select(ProviderLicence).where(
        ProviderLicence.status == "verified",
        ProviderLicence.valid_until >= today,
        ProviderLicence.valid_until <= today + timedelta(days=max(LICENCE_THRESHOLDS)),
        # No reminder once a later licence of the same lawyer is verified (a renewal).
        ~exists().where(
            renewed.provider_id == ProviderLicence.provider_id,
            renewed.status == "verified",
            renewed.valid_until > ProviderLicence.valid_until,
        ),
    )
    queued = 0
    for licence in (await session.scalars(stmt)).all():
        left = (licence.valid_until - today).days
        threshold = min(t for t in LICENCE_THRESHOLDS if left <= t)
        await notifications.enqueue(
            session,
            owner.user_id,
            "licence_expiring",
            {"licence_id": licence.id},
            f"licence:{licence.id}:{licence.valid_until.isoformat()}:{threshold}",
        )
        queued += 1
    await session.commit()
    if queued:
        log_event(logger, "licence.reminders_checked", due=queued)
    return queued


async def outage_notice(session: AsyncSession, last_beat: datetime, now: datetime) -> bool:
    """After a start that follows more than ten minutes without a heartbeat. The caller
    commits."""
    if now - last_beat <= DOWN_NOTICE_AFTER:
        return False
    owner = await staff_repo.active_owner(session)
    if owner is None:
        return False
    since = int(last_beat.timestamp())
    await notifications.enqueue(
        session,
        owner.user_id,
        "bot_was_down",
        {"since": since, "until": int(now.timestamp())},
        f"down:{since}",
    )
    return True
