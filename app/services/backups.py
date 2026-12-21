"""The OWNER's view of backups and the alerts when they fail or stop (docs/ux/flows.md,
برش ۶, ک۵۱-ک۵۳)."""

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.logging import log_event
from app.models import BackupRun, StaffMember
from app.repositories import backups as repo
from app.repositories import staff as staff_repo
from app.services import notifications

logger = logging.getLogger(__name__)

# Failed runs older than this are not announced any more (a restart after a long outage
# should not bring a stack of old alerts).
FAILED_LOOKBACK = timedelta(days=2)


@dataclass(frozen=True)
class BackupPanel:
    configured: bool
    last_ok: BackupRun | None
    failed: BackupRun | None  # the latest failure after the last good backup
    restore: BackupRun | None
    keep_days: int | None


class Backups:
    def __init__(self, *, configured: bool, keep_days: int | None, alert_hours: int) -> None:
        self.configured = configured
        self.keep_days = keep_days
        self.alert_hours = alert_hours

    async def panel(self, session: AsyncSession, member: StaffMember) -> BackupPanel | None:
        """For an active OWNER only; None for anyone else."""
        if member.role != "OWNER" or not member.is_active:
            await session.commit()
            log_event(logger, "backup_panel.denied", staff_id=member.id)
            return None
        last_ok = await repo.latest_ok(session)
        failures = await repo.failed_since(session, last_ok.finished_at if last_ok else None)
        view = BackupPanel(
            configured=self.configured,
            last_ok=last_ok,
            failed=failures[-1] if failures else None,
            restore=await repo.latest_restore(session),
            keep_days=self.keep_days,
        )
        await session.commit()
        return view

    async def alerts(self, session: AsyncSession, now: datetime) -> int:
        """Queue a notice for each failed run since the last good backup (each once), and one
        when no backup succeeded for BACKUP_ALERT_HOURS (once per such period)."""
        owner = await staff_repo.active_owner(session)
        if owner is None:
            await session.commit()
            return 0
        last_ok = await repo.latest_ok(session)
        since = now - FAILED_LOOKBACK
        if last_ok is not None and last_ok.finished_at is not None:
            since = max(since, last_ok.finished_at)
        queued = 0
        for failed in await repo.failed_since(session, since):
            await notifications.enqueue(
                session,
                owner.user_id,
                "backup_failed",
                {"run_id": failed.id},
                f"backup_failed:{failed.id}",
            )
            queued += 1
        reference = last_ok.finished_at if last_ok and last_ok.finished_at else owner.created_at
        if self.configured and now - reference > timedelta(hours=self.alert_hours):
            last_id = last_ok.id if last_ok else 0
            await notifications.enqueue(
                session,
                owner.user_id,
                "backup_stale",
                {"run_id": last_id, "hours": self.alert_hours},
                f"backup_stale:{last_id}",
            )
            queued += 1
        await session.commit()
        return queued
