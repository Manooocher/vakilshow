"""Backup runs (AC-20)."""

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import BackupRun


async def fail_running(session: AsyncSession, now: datetime) -> int:
    """Runs left "running" by a process that stopped. Only called while holding the backup
    lock, so no other backup can be running."""
    result = await session.execute(
        update(BackupRun)
        .where(BackupRun.status == "running")
        .values(status="failed", reason="other", finished_at=now)
        .returning(BackupRun.id)
    )
    return len(result.all())


async def start(session: AsyncSession, now: datetime) -> int:
    run = BackupRun(started_at=now, status="running")
    session.add(run)
    await session.flush()
    return run.id


async def finish_ok(
    session: AsyncSession,
    run_id: int,
    now: datetime,
    *,
    file_name: str,
    size_bytes: int,
    sha256: str,
    records: int,
    files: int,
) -> None:
    await session.execute(
        update(BackupRun)
        .where(BackupRun.id == run_id, BackupRun.status == "running")
        .values(
            status="ok",
            finished_at=now,
            file_name=file_name,
            size_bytes=size_bytes,
            sha256=sha256,
            records=records,
            files=files,
        )
    )


async def finish_failed(session: AsyncSession, run_id: int, now: datetime, reason: str) -> None:
    await session.execute(
        update(BackupRun)
        .where(BackupRun.id == run_id, BackupRun.status == "running")
        .values(status="failed", reason=reason, finished_at=now)
    )


async def latest_ok(session: AsyncSession) -> BackupRun | None:
    stmt = (
        select(BackupRun)
        .where(BackupRun.status == "ok")
        .order_by(BackupRun.finished_at.desc(), BackupRun.id.desc())
        .limit(1)
    )
    return (await session.scalars(stmt)).first()


async def failed_since(session: AsyncSession, after: datetime | None) -> Sequence[BackupRun]:
    stmt = select(BackupRun).where(BackupRun.status == "failed").order_by(BackupRun.id)
    if after is not None:
        stmt = stmt.where(BackupRun.finished_at > after)
    return (await session.scalars(stmt)).all()


async def latest_restore(session: AsyncSession) -> BackupRun | None:
    stmt = (
        select(BackupRun)
        .where(BackupRun.restore_checked_at.is_not(None))
        .order_by(BackupRun.restore_checked_at.desc())
        .limit(1)
    )
    return (await session.scalars(stmt)).first()


async def run(session: AsyncSession, run_id: int) -> BackupRun | None:
    return await session.get(BackupRun, run_id)


async def by_name(session: AsyncSession, file_name: str) -> BackupRun | None:
    stmt = select(BackupRun).where(BackupRun.file_name == file_name)
    return (await session.scalars(stmt)).first()


async def recent(session: AsyncSession, limit: int) -> Sequence[BackupRun]:
    stmt = select(BackupRun).order_by(BackupRun.id.desc()).limit(limit)
    return (await session.scalars(stmt)).all()


async def expired_files(
    session: AsyncSession, before: datetime, keep_id: int
) -> Sequence[BackupRun]:
    """Good backups older than `before` whose file is still on the server, except `keep_id`
    (the newest good one, never removed)."""
    stmt = select(BackupRun).where(
        BackupRun.status == "ok",
        BackupRun.file_deleted_at.is_(None),
        BackupRun.finished_at < before,
        BackupRun.id != keep_id,
    )
    return (await session.scalars(stmt)).all()


async def mark_file_deleted(session: AsyncSession, run_id: int, now: datetime) -> None:
    await session.execute(
        update(BackupRun).where(BackupRun.id == run_id).values(file_deleted_at=now)
    )


async def record_restore(session: AsyncSession, run_id: int, ok: bool, now: datetime) -> None:
    await session.execute(
        update(BackupRun)
        .where(BackupRun.id == run_id)
        .values(restore_checked_at=now, restore_ok=ok)
    )
