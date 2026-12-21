"""One backup run: the lock, the record in backup_runs, the file, and the removal of backups
past BACKUP_RETENTION_DAYS (docs/runbooks/backup-restore.md)."""

import asyncio
import errno
import hashlib
import logging
import os
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import BinaryIO

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.backup import archive
from app.config import StorageSettings
from app.logging import log_event
from app.repositories import backups as repo

logger = logging.getLogger(__name__)

NAME = re.compile(r"backup-\d{8}T\d{6}Z\.vkb")
# pg_try_advisory_lock key: one backup at a time on this database.
LOCK_KEY = 0x766B_6231


@dataclass(frozen=True)
class Outcome:
    status: str  # ok, failed, busy
    run_id: int = 0
    reason: str = ""
    file_name: str = ""
    size_bytes: int = 0
    sha256: str = ""
    records: int = 0
    files: int = 0
    missing: int = 0
    removed: int = 0


class _Hashing:
    """Counts and hashes what is written, so the record holds the file's own checksum."""

    def __init__(self, raw: BinaryIO) -> None:
        self._raw = raw
        self.digest = hashlib.sha256()
        self.size = 0

    def write(self, data: bytes, /) -> int:
        self._raw.write(data)
        self.digest.update(data)
        self.size += len(data)
        return len(data)


def file_name(now: datetime) -> str:
    return f"backup-{now:%Y%m%dT%H%M%SZ}.vkb"


def backup_path(settings: StorageSettings, name: str) -> Path:
    """The path of a backup on the server, for a name that looks like one of ours."""
    if not NAME.fullmatch(name):
        raise ValueError("not a backup name")
    return settings.backup_dir / name


def _create_private(path: Path) -> BinaryIO:
    """A new file only the bot's user can read; fails if it exists."""
    return open(path, "xb", opener=lambda p, f: os.open(p, f, 0o600))


def _remove_partials(folder: Path) -> None:
    for leftover in folder.glob(".backup-*.part"):
        leftover.unlink(missing_ok=True)


def _reason(exc: BaseException) -> str:
    if isinstance(exc, archive.DumpFailedError):
        return "dump"
    if isinstance(exc, archive.FilesFailedError):
        return "files"
    if isinstance(exc, OSError) and exc.errno == errno.ENOSPC:
        return "space"
    return "other"


async def run(
    settings: StorageSettings,
    engine: AsyncEngine,
    sessionmaker: async_sessionmaker[AsyncSession],
    now: datetime,
) -> Outcome:
    async with engine.connect() as lock:
        if not await lock.scalar(text("SELECT pg_try_advisory_lock(:key)"), {"key": LOCK_KEY}):
            log_event(logger, "backup.busy")
            return Outcome("busy")
        try:
            return await _locked(settings, engine, sessionmaker, now)
        finally:
            await lock.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": LOCK_KEY})
            await lock.commit()


async def _locked(
    settings: StorageSettings,
    engine: AsyncEngine,
    sessionmaker: async_sessionmaker[AsyncSession],
    now: datetime,
) -> Outcome:
    async with sessionmaker() as session:
        await repo.fail_running(session, now)
        run_id = await repo.start(session, now)
        await session.commit()

    async def failed(reason: str, exc: BaseException | None = None) -> Outcome:
        async with sessionmaker() as session:
            await repo.finish_failed(session, run_id, now, reason)
            await session.commit()
        log_event(
            logger,
            "backup.failed",
            level=logging.ERROR,
            run_id=run_id,
            reason=reason,
            error=type(exc).__name__ if exc else "",
        )
        return Outcome("failed", run_id=run_id, reason=reason)

    if settings.backup_public_key is None:
        return await failed("key")
    name = file_name(now)
    folder = settings.backup_dir
    part = folder / f".{name}.part"
    try:
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        _remove_partials(folder)
        with await asyncio.to_thread(_create_private, part) as handle:
            hashing = _Hashing(handle)
            made = await archive.make(
                settings,
                engine,
                hashing,
                settings.backup_public_key,
                now,
                run_id=run_id,
                file_name=name,
            )
            handle.flush()
            os.fsync(handle.fileno())
        part.rename(folder / name)
        directory = os.open(folder, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    except Exception as exc:
        part.unlink(missing_ok=True)
        return await failed(_reason(exc), exc)

    async with sessionmaker() as session:
        await repo.finish_ok(
            session,
            run_id,
            now,
            file_name=name,
            size_bytes=hashing.size,
            sha256=hashing.digest.hexdigest(),
            records=made.records,
            files=made.files,
        )
        await session.commit()
    removed = await prune(settings, sessionmaker, now, keep_id=run_id)
    log_event(
        logger,
        "backup.done",
        run_id=run_id,
        size=hashing.size,
        records=made.records,
        files=made.files,
        missing=len(made.missing),
        removed=removed,
    )
    return Outcome(
        "ok",
        run_id=run_id,
        file_name=name,
        size_bytes=hashing.size,
        sha256=hashing.digest.hexdigest(),
        records=made.records,
        files=made.files,
        missing=len(made.missing),
        removed=removed,
    )


async def prune(
    settings: StorageSettings,
    sessionmaker: async_sessionmaker[AsyncSession],
    now: datetime,
    *,
    keep_id: int,
) -> int:
    """Remove backup files older than BACKUP_RETENTION_DAYS; nothing while it is unset."""
    if settings.backup_retention_days is None:
        return 0
    before = now - timedelta(days=settings.backup_retention_days)
    removed = 0
    async with sessionmaker() as session:
        for old in await repo.expired_files(session, before, keep_id):
            if old.file_name and NAME.fullmatch(old.file_name):
                (settings.backup_dir / old.file_name).unlink(missing_ok=True)
            await repo.mark_file_deleted(session, old.id, now)
            removed += 1
        await session.commit()
    return removed
