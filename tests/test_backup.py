"""Backup and restore (AC-20): a backup made from real data is restored into a new, empty
database and empty folders; record counts and file checksums must match, and every document
must open. Refusals: a non-empty target, another data key, another private key, paths outside
the storage folders."""

import errno
import hashlib
import io
import json
import os
import stat
import tarfile
from collections.abc import AsyncIterator
from datetime import timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
import pytest_asyncio
from pydantic import SecretStr
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.backup import archive, runner
from app.backup.crypto import (
    BackupDamagedError,
    BackupKeyError,
    DecryptingReader,
    EncryptingWriter,
    generate_keypair,
    load_private_key,
    load_public_key,
)
from app.config import Settings, StorageSettings
from app.crypto import Cipher, decode_key, generate_key
from app.db import create_engine
from app.models import Attachment, BackupRun, Base, ServiceRequest
from app.services import heartbeat
from app.storage import FileStorage
from tests.case_helpers import OTHER_CUSTOMER, submitted
from tests.conftest import MakeFile, MakeService
from tests.harness import FakeTelegram
from tests.sealed_data import every_sealed_kind

KEYS = generate_keypair()
SECRET, PUBLIC = KEYS


def storage_settings(settings: Settings, root: Path, **extra: Any) -> Settings:
    return settings.model_copy(
        update={
            "uploads_dir": root / "uploads",
            "files_dir": root / "files",
            "backup_dir": root / "backups",
            "backup_public_key": PUBLIC,
            **extra,
        }
    )


def checksums(folder: Path) -> dict[str, str]:
    storage = FileStorage(folder)
    found: dict[str, str] = {}
    for name, _ in storage.entries():
        data = storage.read(name)
        if data is not None:
            found[name] = hashlib.sha256(data).hexdigest()
    return found


async def counts(engine: AsyncEngine) -> dict[str, int]:
    async with engine.connect() as conn:
        return await archive._counts(conn)


@pytest_asyncio.fixture
async def empty_database(engine: AsyncEngine) -> AsyncIterator[str]:
    """A new database with nothing in it, on the test server: the restore target."""
    name = f"restore_{uuid4().hex[:12]}"
    async with engine.connect() as raw:
        conn = await raw.execution_options(isolation_level="AUTOCOMMIT")
        await conn.execute(text(f'CREATE DATABASE "{name}"'))
    yield name
    async with engine.connect() as raw:
        conn = await raw.execution_options(isolation_level="AUTOCOMMIT")
        await conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))


@pytest_asyncio.fixture
async def data(
    tg: FakeTelegram, session: AsyncSession, make_service: MakeService, make_file: MakeFile
) -> AsyncIterator[None]:
    """Two people's requests with their documents, and a free file."""
    await make_service()
    await submitted(tg, session)
    await submitted(tg, session, OTHER_CUSTOMER)
    await make_file()
    yield


async def back_up(
    source: StorageSettings,
    engine: AsyncEngine,
    sessionmaker: async_sessionmaker[AsyncSession],
) -> runner.Outcome:
    outcome = await runner.run(source, engine, sessionmaker, heartbeat.now_utc())
    assert outcome.status == "ok", outcome
    return outcome


@pytest_asyncio.fixture
async def every_kind(
    data: None,
    tg: FakeTelegram,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    """On top of `data`: every kind of encrypted value the restore check opens."""
    await every_sealed_kind(tg, session, sessionmaker, cipher)


@pytest.mark.usefixtures("every_kind")
async def test_restore_into_an_empty_environment_matches(
    settings: Settings,
    engine: AsyncEngine,
    sessionmaker: async_sessionmaker[AsyncSession],
    tmp_path: Path,
    empty_database: str,
) -> None:
    source = storage_settings(settings, tmp_path)
    outcome = await back_up(source, engine, sessionmaker)
    before = await counts(engine)
    files_before = checksums(source.uploads_dir)
    free_before = checksums(source.files_dir)
    assert len(files_before) >= 3  # two requests' documents and a result file
    assert len(free_before) == 1

    path = source.backup_dir / outcome.file_name
    blob = path.read_bytes()
    assert hashlib.sha256(blob).hexdigest() == outcome.sha256
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    # Encrypted, not just packed.
    assert b"PGDMP" not in blob
    assert b"%PDF" not in blob

    target = storage_settings(
        settings, tmp_path / "restored", database_name=empty_database, backup_public_key=None
    )
    restored = create_engine(target)
    try:
        report = await archive.restore(target, restored, io.BytesIO(blob), SECRET)
        after = await counts(restored)
        async with restored.connect() as conn:
            own = (await conn.execute(select(BackupRun))).one()
    finally:
        await restored.dispose()
    # The dump saw this backup still running; the restore completes its row from the file,
    # so the next backup there does not report it as failed.
    assert (own.status, own.file_name) == ("ok", outcome.file_name)
    assert (own.size_bytes, own.sha256) == (len(blob), outcome.sha256)
    assert own.records == outcome.records

    assert report.ok, report.problems
    assert after == before
    assert sum(after.values()) == outcome.records
    assert after["attachments"] >= 2
    assert after["service_requests"] == 3
    assert checksums(target.uploads_dir) == files_before
    assert checksums(target.files_dir) == free_before
    assert report.decrypted == len(files_before)
    # Every kind of encrypted value was in the backup and opened (the owner's check 2;
    # verifier slice 6, V20): a kind the data lacks, or one that does not open, fails here.
    kinds = [label for label, _, _, _ in archive.SEALED]
    assert set(report.sealed) == set(kinds)
    assert [k for k in kinds if report.sealed[k] < 1] == []
    assert report.sealed[archive.CASE_TEXT] == 3
    assert report.orphans == 0
    assert report.missing_at_backup == []


@pytest.mark.usefixtures("data")
async def test_the_backup_does_not_hold_the_data_key(
    settings: Settings,
    engine: AsyncEngine,
    sessionmaker: async_sessionmaker[AsyncSession],
    tmp_path: Path,
) -> None:
    """The data key reaches the restore only from its own settings: the decrypted backup
    holds neither the key's text nor its bytes (verifier slice 6, check 2)."""
    source = storage_settings(settings, tmp_path)
    outcome = await back_up(source, engine, sessionmaker)
    blob = (source.backup_dir / outcome.file_name).read_bytes()
    reader = DecryptingReader(io.BytesIO(blob), load_private_key(SECRET))
    plain = b"".join(iter(lambda: reader.read(65536), b""))
    assert b"PGDMP" in plain  # really the decrypted archive
    key_text = settings.data_encryption_key.get_secret_value()
    assert key_text.encode() not in plain
    assert decode_key(key_text) not in plain


async def restore_report(
    settings: Settings,
    engine: AsyncEngine,
    sessionmaker: async_sessionmaker[AsyncSession],
    tmp_path: Path,
    empty_database: str,
) -> archive.Report:
    source = storage_settings(settings, tmp_path)
    outcome = await back_up(source, engine, sessionmaker)
    target = storage_settings(settings, tmp_path / "restored", database_name=empty_database)
    restored = create_engine(target)
    try:
        blob = (source.backup_dir / outcome.file_name).read_bytes()
        return await archive.restore(target, restored, io.BytesIO(blob), SECRET)
    finally:
        await restored.dispose()


@pytest.mark.usefixtures("data")
async def test_a_case_description_that_does_not_open_fails_the_restore(
    settings: Settings,
    engine: AsyncEngine,
    sessionmaker: async_sessionmaker[AsyncSession],
    session: AsyncSession,
    tmp_path: Path,
    empty_database: str,
) -> None:
    """Verifier slice 6, V1: damaged case text used to restore as "ok"."""
    damaged = (await session.scalars(select(ServiceRequest).order_by(ServiceRequest.id))).first()
    assert damaged is not None
    damaged.answers_enc = b"not a ciphertext at all"
    await session.commit()
    report = await restore_report(settings, engine, sessionmaker, tmp_path, empty_database)
    assert not report.ok
    assert f"case description {damaged.id}: does not open with the data key" in report.problems
    assert report.sealed[archive.CASE_TEXT] == 1


@pytest.mark.usefixtures("data")
async def test_a_document_name_sealed_for_another_file_fails_the_restore(
    settings: Settings,
    engine: AsyncEngine,
    sessionmaker: async_sessionmaker[AsyncSession],
    session: AsyncSession,
    tmp_path: Path,
    empty_database: str,
) -> None:
    """A value that is real ciphertext but was sealed for another row fails too."""
    first, second = (await session.scalars(select(Attachment).order_by(Attachment.id))).all()[:2]
    first.original_name_enc = second.original_name_enc
    await session.commit()
    report = await restore_report(settings, engine, sessionmaker, tmp_path, empty_database)
    assert f"document name {first.id}: does not open with the data key" in report.problems
    assert report.sealed["document name"] == 1


def test_every_encrypted_column_is_opened_by_the_restore_check() -> None:
    """A new encrypted column must be added to archive.SEALED with its context."""
    checked = {(c.class_.__tablename__, c.key) for _, c, _, _ in archive.SEALED}
    never_written = {("request_status_events", "reason_enc")}
    encrypted = {
        (table.name, column.name)
        for table in Base.metadata.sorted_tables
        for column in table.columns
        if column.name.endswith("_enc")
    }
    assert encrypted - never_written == checked


async def test_a_backup_with_nothing_to_open_proves_nothing(
    settings: Settings,
    engine: AsyncEngine,
    sessionmaker: async_sessionmaker[AsyncSession],
    tmp_path: Path,
    empty_database: str,
) -> None:
    """Verifier slice 6, V2: an empty database used to restore as "ok" with nothing opened.
    The restore test must open at least one document and one case description."""
    report = await restore_report(settings, engine, sessionmaker, tmp_path, empty_database)
    assert not report.ok
    assert "nothing to prove: no document in the backup was opened" in report.problems
    assert "nothing to prove: no case description in the backup was opened" in report.problems
    assert report.decrypted == 0


@pytest.mark.usefixtures("data")
async def test_a_document_deleted_during_the_backup_is_reported_not_failed(
    settings: Settings,
    engine: AsyncEngine,
    sessionmaker: async_sessionmaker[AsyncSession],
    session: AsyncSession,
    tmp_path: Path,
    empty_database: str,
) -> None:
    source = storage_settings(settings, tmp_path)
    gone = (await session.scalars(select(Attachment.storage_key))).first()
    assert gone is not None
    real_read = archive._read_one

    def read_one(storage: FileStorage, key: str) -> bytes | None:
        return None if key == gone else real_read(storage, key)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(archive, "_read_one", read_one)
        outcome = await back_up(source, engine, sessionmaker)
    assert outcome.missing == 1

    target = storage_settings(settings, tmp_path / "restored", database_name=empty_database)
    restored = create_engine(target)
    try:
        blob = (source.backup_dir / outcome.file_name).read_bytes()
        report = await archive.restore(target, restored, io.BytesIO(blob), SECRET)
    finally:
        await restored.dispose()
    assert report.ok, report.problems
    assert report.missing_at_backup == [gone]
    assert report.decrypted == 1


@pytest.mark.usefixtures("data")
async def test_restore_refuses_a_database_that_holds_data(
    settings: Settings,
    engine: AsyncEngine,
    sessionmaker: async_sessionmaker[AsyncSession],
    tmp_path: Path,
) -> None:
    source = storage_settings(settings, tmp_path)
    outcome = await back_up(source, engine, sessionmaker)
    blob = (source.backup_dir / outcome.file_name).read_bytes()
    target = storage_settings(settings, tmp_path / "restored")  # the live test database
    with pytest.raises(archive.NotEmptyError):
        await archive.restore(target, engine, io.BytesIO(blob), SECRET)
    assert not target.uploads_dir.exists()


@pytest.mark.usefixtures("data")
async def test_restore_refuses_non_empty_folders(
    settings: Settings,
    engine: AsyncEngine,
    sessionmaker: async_sessionmaker[AsyncSession],
    tmp_path: Path,
    empty_database: str,
) -> None:
    source = storage_settings(settings, tmp_path)
    outcome = await back_up(source, engine, sessionmaker)
    target = storage_settings(settings, tmp_path / "restored", database_name=empty_database)
    target.files_dir.mkdir(parents=True)
    (target.files_dir / "left-over").write_bytes(b"x")
    restored = create_engine(target)
    try:
        blob = (source.backup_dir / outcome.file_name).read_bytes()
        with pytest.raises(archive.NotEmptyError):
            await archive.restore(target, restored, io.BytesIO(blob), SECRET)
    finally:
        await restored.dispose()


@pytest.mark.usefixtures("data")
async def test_restore_refuses_another_data_key_before_writing(
    settings: Settings,
    engine: AsyncEngine,
    sessionmaker: async_sessionmaker[AsyncSession],
    tmp_path: Path,
    empty_database: str,
) -> None:
    source = storage_settings(settings, tmp_path)
    outcome = await back_up(source, engine, sessionmaker)
    target = storage_settings(
        settings,
        tmp_path / "restored",
        database_name=empty_database,
        data_encryption_key=SecretStr(generate_key()),
    )
    restored = create_engine(target)
    try:
        blob = (source.backup_dir / outcome.file_name).read_bytes()
        with pytest.raises(archive.KeyMismatchError):
            await archive.restore(target, restored, io.BytesIO(blob), SECRET)
        assert sum((await counts(restored)).values()) == 0
    finally:
        await restored.dispose()
    assert checksums(target.uploads_dir) == {}


@pytest.mark.usefixtures("data")
async def test_restore_refuses_another_private_key(
    settings: Settings,
    engine: AsyncEngine,
    sessionmaker: async_sessionmaker[AsyncSession],
    tmp_path: Path,
    empty_database: str,
) -> None:
    source = storage_settings(settings, tmp_path)
    outcome = await back_up(source, engine, sessionmaker)
    other_secret, _ = generate_keypair()
    target = storage_settings(settings, tmp_path / "restored", database_name=empty_database)
    restored = create_engine(target)
    try:
        blob = (source.backup_dir / outcome.file_name).read_bytes()
        with pytest.raises(BackupKeyError):
            await archive.restore(target, restored, io.BytesIO(blob), other_secret)
    finally:
        await restored.dispose()


def crafted(settings: StorageSettings, members: list[tarfile.TarInfo | tuple[str, bytes]]) -> bytes:
    """A backup made by hand, encrypted to our key, with the given entries after a valid
    header: what an attacker who has the public key could send."""
    out = io.BytesIO()
    writer = EncryptingWriter(out, load_public_key(PUBLIC))
    header = json.dumps(
        {
            "format": archive.FORMAT,
            "tables": {},
            "data_key_fingerprint": archive.key_fingerprint(settings),
        }
    ).encode()
    with tarfile.open(fileobj=writer, mode="w|") as tar:  # type: ignore[call-overload]
        info = tarfile.TarInfo("header.json")
        info.size = len(header)
        tar.addfile(info, io.BytesIO(header))
        for member in members:
            if isinstance(member, tarfile.TarInfo):
                tar.addfile(member)
            else:
                name, body = member
                info = tarfile.TarInfo(name)
                info.size = len(body)
                tar.addfile(info, io.BytesIO(body))
    writer.close()
    return out.getvalue()


def symlink(name: str, to: str) -> tarfile.TarInfo:
    info = tarfile.TarInfo(name)
    info.type = tarfile.SYMTYPE
    info.linkname = to
    return info


@pytest.mark.parametrize(
    "member",
    [
        ("uploads/../../escaped", b"x"),
        ("uploads/" + "a" * 31 + "/", b"x"),
        ("files/../uploads/" + "a" * 32, b"x"),
        ("/etc/cron.d/x", b"x"),
        ("uploads/" + "A" * 32, b"x"),
        ("other.txt", b"x"),
        "symlink",
    ],
)
async def test_restore_refuses_entries_outside_the_storage_folders(
    settings: Settings, tmp_path: Path, empty_database: str, member: Any
) -> None:
    target = storage_settings(settings, tmp_path / "restored", database_name=empty_database)
    entry = symlink("uploads/" + "b" * 32, "/etc/passwd") if member == "symlink" else member
    blob = crafted(target, [entry])
    restored = create_engine(target)
    try:
        with pytest.raises(BackupDamagedError):
            await archive.restore(target, restored, io.BytesIO(blob), SECRET)
    finally:
        await restored.dispose()
    assert not (tmp_path / "escaped").exists()
    assert not any(p.is_symlink() for p in tmp_path.rglob("*"))  # noqa: ASYNC240


async def test_restore_refuses_a_cut_backup(
    settings: Settings,
    engine: AsyncEngine,
    sessionmaker: async_sessionmaker[AsyncSession],
    tmp_path: Path,
    empty_database: str,
) -> None:
    source = storage_settings(settings, tmp_path)
    outcome = await back_up(source, engine, sessionmaker)
    blob = (source.backup_dir / outcome.file_name).read_bytes()
    target = storage_settings(settings, tmp_path / "restored", database_name=empty_database)
    restored = create_engine(target)
    try:
        with pytest.raises(BackupDamagedError):
            await archive.restore(target, restored, io.BytesIO(blob[: len(blob) // 2]), SECRET)
    finally:
        await restored.dispose()


# Runs: the lock, the record, failures, removal of old backups.


async def test_one_backup_at_a_time(
    settings: Settings,
    engine: AsyncEngine,
    sessionmaker: async_sessionmaker[AsyncSession],
    session: AsyncSession,
    tmp_path: Path,
) -> None:
    async with engine.connect() as other:
        await other.execute(text("SELECT pg_advisory_lock(:k)"), {"k": runner.LOCK_KEY})
        outcome = await runner.run(
            storage_settings(settings, tmp_path), engine, sessionmaker, heartbeat.now_utc()
        )
        await other.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": runner.LOCK_KEY})
    assert outcome.status == "busy"
    assert (await session.scalars(select(BackupRun))).all() == []


async def test_without_a_key_the_run_fails_with_reason_key(
    settings: Settings,
    engine: AsyncEngine,
    sessionmaker: async_sessionmaker[AsyncSession],
    session: AsyncSession,
    tmp_path: Path,
) -> None:
    source = storage_settings(settings, tmp_path, backup_public_key=None)
    outcome = await runner.run(source, engine, sessionmaker, heartbeat.now_utc())
    assert (outcome.status, outcome.reason) == ("failed", "key")
    run = (await session.scalars(select(BackupRun))).one()
    assert (run.status, run.reason, run.file_name) == ("failed", "key", None)


async def test_a_failing_dump_leaves_no_file(
    settings: Settings,
    engine: AsyncEngine,
    sessionmaker: async_sessionmaker[AsyncSession],
    session: AsyncSession,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bin_dir = tmp_path / "pgbin"
    bin_dir.mkdir()
    fake = bin_dir / "pg_dump"
    fake.write_text("#!/bin/sh\necho 'table secret_name' >&2\nexit 1\n")
    fake.chmod(0o700)
    monkeypatch.setattr(archive, "PG_BIN", bin_dir)
    source = storage_settings(settings, tmp_path)
    outcome = await runner.run(source, engine, sessionmaker, heartbeat.now_utc())
    assert (outcome.status, outcome.reason) == ("failed", "dump")
    assert list(source.backup_dir.iterdir()) == []
    run = (await session.scalars(select(BackupRun))).one()
    assert run.reason == "dump"


async def test_a_missing_dump_program_is_a_dump_failure(
    settings: Settings,
    engine: AsyncEngine,
    sessionmaker: async_sessionmaker[AsyncSession],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(archive, "PG_BIN", tmp_path / "nothing-here")
    outcome = await runner.run(
        storage_settings(settings, tmp_path), engine, sessionmaker, heartbeat.now_utc()
    )
    assert (outcome.status, outcome.reason) == ("failed", "dump")


def test_reasons() -> None:
    assert runner._reason(OSError(errno.ENOSPC, "full")) == "space"
    assert runner._reason(archive.DumpFailedError()) == "dump"
    assert runner._reason(archive.FilesFailedError()) == "files"
    assert runner._reason(PermissionError()) == "other"


async def test_a_run_left_running_is_closed_by_the_next(
    settings: Settings,
    engine: AsyncEngine,
    sessionmaker: async_sessionmaker[AsyncSession],
    session: AsyncSession,
    tmp_path: Path,
) -> None:
    source = storage_settings(settings, tmp_path)
    session.add(BackupRun(status="running", started_at=heartbeat.now_utc() - timedelta(hours=5)))
    await session.commit()
    source.backup_dir.mkdir(parents=True)
    leftover = source.backup_dir / ".backup-20260101T000000Z.vkb.part"
    leftover.write_bytes(b"half")
    await back_up(source, engine, sessionmaker)
    runs = (await session.scalars(select(BackupRun).order_by(BackupRun.id))).all()
    assert [(r.status, r.reason) for r in runs] == [("failed", "other"), ("ok", None)]
    assert not leftover.exists()


async def test_old_backups_are_removed_but_never_the_newest(
    settings: Settings,
    engine: AsyncEngine,
    sessionmaker: async_sessionmaker[AsyncSession],
    session: AsyncSession,
    tmp_path: Path,
) -> None:
    now = heartbeat.now_utc()
    source = storage_settings(settings, tmp_path, backup_retention_days=7)
    source.backup_dir.mkdir(parents=True)
    old = runner.file_name(now - timedelta(days=10))
    (source.backup_dir / old).write_bytes(b"old")
    session.add(
        BackupRun(
            status="ok",
            started_at=now - timedelta(days=10),
            finished_at=now - timedelta(days=10),
            file_name=old,
            size_bytes=3,
            sha256="0" * 64,
            records=1,
            files=0,
        )
    )
    await session.commit()

    # Without a retention period nothing is removed.
    unset = storage_settings(settings, tmp_path, backup_retention_days=None)
    assert await runner.prune(unset, sessionmaker, now, keep_id=0) == 0
    assert (source.backup_dir / old).exists()

    # The only good backup is kept even when it is old.
    only = (await session.scalars(select(BackupRun))).one()
    assert await runner.prune(source, sessionmaker, now, keep_id=only.id) == 0

    outcome = await back_up(source, engine, sessionmaker)
    assert outcome.removed == 1
    assert not (source.backup_dir / old).exists()
    assert (source.backup_dir / outcome.file_name).exists()
    session.expire_all()
    old_run = (await session.scalars(select(BackupRun).where(BackupRun.file_name == old))).one()
    assert old_run.file_deleted_at is not None


def test_backup_names_cannot_leave_the_folder(settings: Settings, tmp_path: Path) -> None:
    source = storage_settings(settings, tmp_path)
    for bad in ("../.env", "backup-20260101T000000Z.vkb/../../x", "/etc/passwd", ".backup-x.part"):
        with pytest.raises(ValueError, match="not a backup name"):
            runner.backup_path(source, bad)
    assert runner.backup_path(source, "backup-20260101T000000Z.vkb").parent == source.backup_dir


def test_backup_read_refuses_bad_names(
    settings: Settings, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from app.backup import commands

    assert commands.read(storage_settings(settings, tmp_path), "../../.env") == 2
    assert commands.read(storage_settings(settings, tmp_path), "backup-20260101T000000Z.vkb") == 1
    assert os.fspath(tmp_path) not in capsys.readouterr().err
