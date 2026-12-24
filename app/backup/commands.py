"""Backup commands of app.cli (docs/runbooks/backup-restore.md).

backup-keygen            print a new key pair: the public key for BACKUP_PUBLIC_KEY, the
                         private key for the OWNER to keep off the server
backup                   make a backup in BACKUP_DIR now
backup-list              list recent backups and their restore tests
backup-read NAME         write a backup to standard output (to copy it off the server)
restore [--from PATH|-]  restore a backup into this empty environment and check it
                         (needs BACKUP_PRIVATE_KEY; see compose.restore.yaml)
backup-restored NAME ok|failed
                         record the result of a restore test of that backup
"""

import asyncio
import json
import shutil
import sys
from pathlib import Path
from typing import BinaryIO

from app.backup import archive, runner
from app.backup.crypto import BackupDamagedError, BackupKeyError, generate_keypair
from app.config import RestoreSettings, StorageSettings
from app.db import create_engine, create_sessionmaker
from app.repositories import backups as repo
from app.services import heartbeat


def keygen() -> int:
    secret, public = generate_keypair()
    print("BACKUP_PUBLIC_KEY (put this in the server's .env):")
    print(public)
    print()
    print("BACKUP PRIVATE KEY (keep this OFF the server; it is the only way to open backups):")
    print(secret)
    return 0


async def backup(settings: StorageSettings) -> int:
    engine = create_engine(settings)
    try:
        outcome = await runner.run(
            settings, engine, create_sessionmaker(engine), heartbeat.now_utc()
        )
    finally:
        await engine.dispose()
    if outcome.status == "busy":
        print("another backup is running; nothing done", file=sys.stderr)
        return 75
    if outcome.status == "failed":
        print(f"backup failed: {outcome.reason} (run {outcome.run_id})", file=sys.stderr)
        return 1
    print(outcome.file_name)
    print(
        f"{outcome.size_bytes} bytes, sha256 {outcome.sha256}, {outcome.records} rows, "
        f"{outcome.files} files, {outcome.missing} deleted during the backup, "
        f"{outcome.removed} old backup(s) removed",
        file=sys.stderr,
    )
    return 0


async def backup_list(settings: StorageSettings) -> int:
    engine = create_engine(settings)
    try:
        async with create_sessionmaker(engine)() as session:
            runs = await repo.recent(session, 30)
    finally:
        await engine.dispose()
    for run in runs:
        restored = (
            "not tested"
            if run.restore_checked_at is None
            else f"restore {'ok' if run.restore_ok else 'FAILED'} {run.restore_checked_at:%Y-%m-%d}"
        )
        where = "removed" if run.file_deleted_at else (run.file_name or "-")
        print(
            f"{run.id}\t{run.started_at:%Y-%m-%d %H:%M}Z\t{run.status}\t{run.reason or ''}\t"
            f"{where}\t{run.size_bytes or 0}\t{run.sha256 or ''}\t{restored}"
        )
    return 0


def read(settings: StorageSettings, name: str) -> int:
    try:
        path = runner.backup_path(settings, name)
    except ValueError:
        print("not a backup name (backup-YYYYMMDDTHHMMSSZ.vkb)", file=sys.stderr)
        return 2
    if not path.is_file():
        print("no such backup on this server", file=sys.stderr)
        return 1
    with path.open("rb") as handle:
        shutil.copyfileobj(handle, sys.stdout.buffer)
    sys.stdout.flush()
    return 0


async def restored(settings: StorageSettings, name: str, result: str) -> int:
    engine = create_engine(settings)
    try:
        async with create_sessionmaker(engine)() as session:
            run = await repo.by_name(session, name)
            if run is None:
                print("no backup with that name was recorded here", file=sys.stderr)
                return 1
            await repo.record_restore(session, run.id, result == "ok", heartbeat.now_utc())
            await session.commit()
    finally:
        await engine.dispose()
    return 0


def _open(source: str) -> BinaryIO:
    if source == "-":
        return sys.stdin.buffer
    return Path(source).open("rb")  # closed by the caller


async def restore(settings: RestoreSettings, source: str) -> int:
    engine = create_engine(settings)
    stream = _open(source)
    try:
        report = await archive.restore(
            settings, engine, stream, settings.backup_private_key.get_secret_value()
        )
    except (BackupKeyError, BackupDamagedError, archive.KeyMismatchError) as exc:
        print(f"restore refused: {exc}", file=sys.stderr)
        return 1
    except archive.NotEmptyError as exc:
        print(f"restore refused: {exc}", file=sys.stderr)
        return 2
    except archive.DumpFailedError as exc:
        print(f"restore failed: {exc}", file=sys.stderr)
        return 1
    finally:
        if stream is not sys.stdin.buffer:
            stream.close()
        await engine.dispose()
    print(json.dumps(report.as_dict(), indent=1, sort_keys=True))
    summary = (
        f"{sum(report.tables.values())} rows in {len(report.tables)} tables, "
        f"{report.uploads} documents ({report.decrypted} opened with the data key), "
        f"{report.sealed.get(archive.CASE_TEXT, 0)} case descriptions and "
        f"{sum(report.sealed.values())} encrypted values in all opened, "
        f"{report.free_files} free files"
    )
    if report.ok:
        print(f"restore check passed: {summary}", file=sys.stderr)
        return 0
    print(f"restore check FAILED ({len(report.problems)} problem(s)): {summary}", file=sys.stderr)
    for problem in report.problems:
        print(f"- {problem}", file=sys.stderr)
    return 1


def run_restore(settings: RestoreSettings, source: str) -> int:
    return asyncio.run(restore(settings, source))
