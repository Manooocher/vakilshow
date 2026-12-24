"""Making a backup and restoring it into an empty environment (AC-20;
docs/runbooks/backup-restore.md).

A backup is one encrypted tar stream:

    header.json    format, time, row count of every table, the data key's id and fingerprint
    db.dump        pg_dump custom format, taken from the snapshot the counts were made in
    uploads/<key>  each encrypted document, as stored
    files/<key>    each free file, as stored
    manifest.json  checksum of every file, and documents the database listed but that were
                   gone from disk by the time the files were read (deleted meanwhile)

Restoring writes into an empty database and empty folders, then checks the row counts, every
checksum, that each live document row has its file, that each free file matches its row, and
that every document opens with the data key.
"""

import asyncio
import hashlib
import hmac
import io
import json
import os
import re
import tarfile
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import IO, Any, BinaryIO

from sqlalchemy import func, select, table, text, update
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine
from sqlalchemy.orm import InstrumentedAttribute

from app.backup.crypto import (
    BackupDamagedError,
    DecryptingReader,
    EncryptingWriter,
    Sink,
    load_private_key,
    load_public_key,
)
from app.config import CoreSettings, StorageSettings
from app.crypto import Cipher, DecryptionError, decode_key
from app.models import (
    Attachment,
    BackupRun,
    ContactDetail,
    Delivery,
    FormDraft,
    FreeFile,
    InformationRequest,
    Payment,
    PendingInput,
    Quote,
    ServiceRequest,
    SupportMessage,
)
from app.services.cases import (
    answer_context,
    note_context,
    phone_context,
    question_context,
    reference_context,
    scope_context,
)
from app.services.documents import file_context, name_context
from app.services.inputs import data_context
from app.services.intake import draft_context, request_context
from app.services.support import body_context
from app.storage import FileStorage

FORMAT = 1
PG_BIN = Path(os.environ.get("PG_CLIENT_DIR", "/opt/pgclient")) / "bin"
PG_LIB = Path(os.environ.get("PG_CLIENT_DIR", "/opt/pgclient")) / "lib"
# Document statuses whose file must exist (pending: prepared, not yet sent).
LIVE = ("pending", "accepted")
_KEY = re.compile(r"[a-f0-9]{32}")
# A stored file is at most 15 MB (uploads.MAX_DOCUMENT_BYTES); anything far larger in an
# archive is not ours.
MAX_MEMBER = 64 * 1024 * 1024
DUMP_IN_MEMORY = 64 * 1024 * 1024
COPY_CHUNK = 1 << 20


class DumpFailedError(RuntimeError):
    """pg_dump or pg_restore exited with an error."""


class FilesFailedError(RuntimeError):
    """A stored file could not be read."""


class NotEmptyError(RuntimeError):
    """The restore target already holds data."""


class KeyMismatchError(RuntimeError):
    """The data key of the restore environment is not the one the backup was made with."""


@dataclass
class Made:
    records: int
    files: int
    missing: list[str]


@dataclass
class Report:
    tables: dict[str, int] = field(default_factory=dict)
    uploads: int = 0
    free_files: int = 0
    decrypted: int = 0
    # Encrypted database values opened with the data key, by kind (CASE_TEXT and the rest).
    sealed: dict[str, int] = field(default_factory=dict)
    missing_at_backup: list[str] = field(default_factory=list)
    orphans: int = 0
    problems: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "records": sum(self.tables.values()),
            "tables": self.tables,
            "uploads": self.uploads,
            "free_files": self.free_files,
            "decrypted": self.decrypted,
            "sealed_values_opened": self.sealed,
            "missing_at_backup": self.missing_at_backup,
            "orphan_files": self.orphans,
            "problems": self.problems,
        }


CASE_TEXT = "case description"
# Every encrypted column the app writes, the row values its context is built from, and that
# context, so the restore proves each one opens (verifier slice 6, V1). The same functions
# the services seal with, so a changed context fails here too. RequestStatusEvent.reason_enc
# is never written by the app and is not listed.
type Context = Callable[[Sequence[Any]], str]
type Column = InstrumentedAttribute[Any]
SEALED: tuple[tuple[str, Column, tuple[Column, ...], Context], ...] = (
    (CASE_TEXT, ServiceRequest.answers_enc, (ServiceRequest.tracking_code,),
     lambda r: request_context(r[1])),
    ("form draft", FormDraft.answers_enc, (FormDraft.user_id, FormDraft.service_id),
     lambda r: draft_context(r[1], r[2])),
    ("document name", Attachment.original_name_enc, (Attachment.storage_key,),
     lambda r: name_context(r[1])),
    ("half-written input", PendingInput.data_enc, (PendingInput.user_id,),
     lambda r: data_context(r[1])),
    ("office question", InformationRequest.question_enc, (InformationRequest.request_id,),
     lambda r: question_context(r[1])),
    ("answer to a question", InformationRequest.answer_enc, (InformationRequest.request_id,),
     lambda r: answer_context(r[1])),
    ("quote scope", Quote.scope_enc, (Quote.request_id,), lambda r: scope_context(r[1])),
    ("phone number", ContactDetail.phone_enc, (ContactDetail.request_id,),
     lambda r: phone_context(r[1])),
    ("payment reference", Payment.reference_enc, (Payment.request_id,),
     lambda r: reference_context(r[1])),
    ("result note", Delivery.note_enc, (Delivery.request_id,), lambda r: note_context(r[1])),
    ("support message", SupportMessage.body_enc, (SupportMessage.ticket_id,),
     lambda r: body_context(r[1])),
)  # fmt: skip


async def _open_sealed(conn: AsyncConnection, cipher: Cipher, report: Report) -> None:
    """Open every encrypted value in the restored database with the data key, which the
    restore environment has from its own settings and never from the backup."""
    for label, column, keys, context in SEALED:
        table_ = column.class_.__table__
        rows = await conn.execute(
            select(table_.c.id, *keys, column).where(column.is_not(None)).order_by(table_.c.id)
        )
        opened = 0
        for row in rows:
            try:
                cipher.decrypt(row[-1], context(row))
            except DecryptionError:
                report.problems.append(f"{label} {row[0]}: does not open with the data key")
            else:
                opened += 1
        report.sealed[label] = opened


def key_fingerprint(settings: StorageSettings) -> str:
    """Tells whether two environments hold the same data key, without revealing it."""
    raw = decode_key(settings.data_encryption_key.get_secret_value())
    return hmac.new(raw, b"vakil data key fingerprint", hashlib.sha256).hexdigest()[:16]


def pg_env(settings: CoreSettings) -> dict[str, str]:
    """Connection settings for the PostgreSQL client tools, for the child process only."""
    return {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "LD_LIBRARY_PATH": str(PG_LIB),
        "PGHOST": settings.database_host,
        "PGPORT": str(settings.database_port),
        "PGUSER": settings.database_user,
        "PGPASSWORD": settings.postgres_password.get_secret_value(),
        "PGDATABASE": settings.database_name,
    }


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _add(tar: tarfile.TarFile, name: str, data: bytes | IO[bytes], size: int, when: float) -> None:
    info = tarfile.TarInfo(name)
    info.size = size
    info.mtime = int(when)
    info.mode = 0o600
    stream = io.BytesIO(data) if isinstance(data, bytes) else data
    tar.addfile(info, stream)


def _json(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=1).encode()


async def _counts(conn: AsyncConnection) -> dict[str, int]:
    names = (
        await conn.scalars(
            text("SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY 1")
        )
    ).all()
    counts: dict[str, int] = {}
    for name in names:
        count = await conn.scalar(select(func.count()).select_from(table(name, schema="public")))
        counts[name] = int(count or 0)
    return counts


async def _run_pg(
    program: str, args: list[str], env: dict[str, str], stdout: IO[bytes] | None
) -> None:
    try:
        process = await asyncio.create_subprocess_exec(
            str(PG_BIN / program),
            *args,
            env=env,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE if stdout is not None else asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
    except OSError as exc:
        raise DumpFailedError(f"{program} could not start") from exc
    if process.stderr is None:
        raise DumpFailedError(f"{program} did not start")
    errors = asyncio.create_task(process.stderr.read())
    if stdout is not None and process.stdout is not None:
        while chunk := await process.stdout.read(COPY_CHUNK):
            await asyncio.to_thread(stdout.write, chunk)
    code = await process.wait()
    await errors  # its text may name tables or rows: never logged
    if code != 0:
        raise DumpFailedError(f"{program} exited with {code}")


def _read_one(storage: FileStorage, key: str) -> bytes | None:
    try:
        return storage.read(key)
    except OSError as exc:
        raise FilesFailedError("a stored file could not be read") from exc


async def make(
    settings: StorageSettings,
    engine: AsyncEngine,
    out: Sink,
    recipient_text: str,
    now: datetime,
    *,
    run_id: int = 0,
    file_name: str = "",
) -> Made:
    """Write one encrypted backup to `out`. run_id and file_name name the backup_runs row of
    this backup, which the dump holds as still running: a restore completes it."""
    recipient = load_public_key(recipient_text)
    uploads = FileStorage(settings.uploads_dir)
    free = FileStorage(settings.files_dir)
    with tempfile.SpooledTemporaryFile(max_size=DUMP_IN_MEMORY) as spool:
        async with engine.connect() as raw:
            conn = await raw.execution_options(
                isolation_level="REPEATABLE READ", postgresql_readonly=True
            )
            async with conn.begin():
                snapshot = str(await conn.scalar(text("SELECT pg_export_snapshot()")))
                counts = await _counts(conn)
                live = set(
                    (
                        await conn.scalars(
                            select(Attachment.storage_key).where(Attachment.status.in_(LIVE))
                        )
                    ).all()
                )
                await _run_pg(
                    "pg_dump",
                    ["--format=custom", "--no-owner", "--no-privileges", f"--snapshot={snapshot}"],
                    pg_env(settings),
                    spool,
                )
        upload_keys = {name for name, _ in uploads.entries() if _KEY.fullmatch(name)} | live
        free_keys = {name for name, _ in free.entries() if _KEY.fullmatch(name)}
        header = {
            "format": FORMAT,
            "created_at": now.isoformat(),
            "tables": counts,
            "data_key_id": settings.data_encryption_key_id,
            "data_key_fingerprint": key_fingerprint(settings),
            "run_id": run_id,
            "file_name": file_name,
        }
        when = now.timestamp()

        def write() -> dict[str, Any]:
            """One file in memory at a time (at most 15 MB), hashed as it is added."""
            manifest: dict[str, Any] = {"uploads": {}, "files": {}}
            writer = EncryptingWriter(out, recipient)
            with tarfile.open(fileobj=writer, mode="w|", format=tarfile.PAX_FORMAT) as tar:  # type: ignore[call-overload]
                body = _json(header)
                _add(tar, "header.json", body, len(body), when)
                size = spool.seek(0, os.SEEK_END)
                spool.seek(0)
                _add(tar, "db.dump", spool, size, when)
                for folder, storage, keys in (
                    ("uploads", uploads, upload_keys),
                    ("files", free, free_keys),
                ):
                    for key in sorted(keys):
                        data = _read_one(storage, key)
                        if data is None:  # deleted since it was listed
                            continue
                        _add(tar, f"{folder}/{key}", data, len(data), when)
                        manifest[folder][key] = _sha256(data)
                manifest["missing_at_backup"] = sorted(live - set(manifest["uploads"]))
                body = _json(manifest)
                _add(tar, "manifest.json", body, len(body), when)
            writer.close()
            return manifest

        written = await asyncio.to_thread(write)
    return Made(
        records=sum(counts.values()),
        files=len(written["uploads"]) + len(written["files"]),
        missing=written["missing_at_backup"],
    )


# Restore


async def _database_empty(engine: AsyncEngine) -> bool:
    async with engine.connect() as conn:
        tables = await conn.scalar(
            text("SELECT count(*) FROM pg_tables WHERE schemaname = 'public'")
        )
    return not tables


def _folder_empty(path: Path) -> bool:
    return not path.exists() or not any(path.iterdir())


def _member_data(tar: tarfile.TarFile, member: tarfile.TarInfo) -> bytes:
    if not member.isfile() or member.size > MAX_MEMBER:
        raise BackupDamagedError("the backup holds an unexpected entry")
    handle = tar.extractfile(member)
    if handle is None:
        raise BackupDamagedError("the backup holds an unexpected entry")
    return handle.read()


@dataclass
class _Unpacked:
    header: dict[str, Any]
    manifest: dict[str, Any]
    uploads: dict[str, str]
    files: dict[str, str]


def _unpack(
    reader: DecryptingReader,
    settings: StorageSettings,
    dump: IO[bytes],
) -> _Unpacked:
    """Read the stream: check the data key before anything is written, then write every file
    under its key (any other path is refused) and the dump to `dump`."""
    uploads = FileStorage(settings.uploads_dir)
    free = FileStorage(settings.files_dir)
    header: dict[str, Any] | None = None
    manifest: dict[str, Any] | None = None
    written_uploads: dict[str, str] = {}
    written_files: dict[str, str] = {}
    try:
        with tarfile.open(fileobj=reader, mode="r|") as tar:  # type: ignore[call-overload]
            for member in tar:
                name = member.name
                if header is None:
                    if name != "header.json":
                        raise BackupDamagedError("this is not a backup of this bot")
                    header = json.loads(_member_data(tar, member))
                    if header.get("format") != FORMAT:
                        raise BackupDamagedError("this backup was made by another version")
                    if header.get("data_key_fingerprint") != key_fingerprint(settings):
                        raise KeyMismatchError(
                            "DATA_ENCRYPTION_KEY here is not the key this backup was made with"
                        )
                elif name == "db.dump":
                    handle = tar.extractfile(member) if member.isfile() else None
                    if handle is None:
                        raise BackupDamagedError("the backup holds an unexpected entry")
                    while chunk := handle.read(COPY_CHUNK):
                        dump.write(chunk)
                elif name.startswith(("uploads/", "files/")):
                    folder, _, key = name.partition("/")
                    if not _KEY.fullmatch(key):
                        raise BackupDamagedError("the backup holds an unexpected entry")
                    data = _member_data(tar, member)
                    target = uploads if folder == "uploads" else free
                    target.write(key, data)
                    (written_uploads if folder == "uploads" else written_files)[key] = _sha256(data)
                elif name == "manifest.json":
                    manifest = json.loads(_member_data(tar, member))
                else:
                    raise BackupDamagedError("the backup holds an unexpected entry")
    except tarfile.TarError:
        raise BackupDamagedError("the backup is damaged") from None
    reader.read()  # the rest, so the final chunk is authenticated
    if not reader.finished or header is None or manifest is None:
        raise BackupDamagedError("the backup is cut short")
    return _Unpacked(header, manifest, written_uploads, written_files)


async def restore(
    settings: StorageSettings, engine: AsyncEngine, src: BinaryIO, private_text: str
) -> Report:
    """Restore into an empty database and empty folders, then check what came back."""
    private = load_private_key(private_text)
    if not await _database_empty(engine) or not all(
        _folder_empty(p) for p in (settings.uploads_dir, settings.files_dir)
    ):
        raise NotEmptyError("restore only into an empty database and empty folders")
    with tempfile.NamedTemporaryFile(prefix="restore-", suffix=".dump") as dump:
        counted = _Counting(src)
        reader = DecryptingReader(counted, private)
        unpacked = await asyncio.to_thread(_unpack, reader, settings, dump)
        dump.flush()
        await _run_pg(
            "pg_restore",
            [
                "--exit-on-error",
                "--no-owner",
                "--no-privileges",
                "--dbname",
                settings.database_name,
                dump.name,
            ],
            pg_env(settings),
            None,
        )
    report = await verify(settings, engine, unpacked)
    if report.ok:
        await _complete_own_run(engine, unpacked, counted)
    return report


class _Counting:
    """Counts and hashes the backup file as it is read: the restored row of this backup gets
    the file's own size and checksum."""

    def __init__(self, src: BinaryIO) -> None:
        self._src = src
        self.size = 0
        self.digest = hashlib.sha256()

    def read(self, size: int = -1, /) -> bytes:
        data = self._src.read(size)
        self.size += len(data)
        self.digest.update(data)
        return data


async def _complete_own_run(engine: AsyncEngine, unpacked: _Unpacked, counted: _Counting) -> None:
    """The dump was taken while this backup was running, so its row says "running"; left so,
    the next backup would record it as failed and alert the OWNER. Complete it from the
    header and from the file just read. Runs after the checks, so they saw the dump as is."""
    header = unpacked.header
    run_id = int(header.get("run_id") or 0)
    if not run_id:
        return
    created = datetime.fromisoformat(str(header["created_at"]))
    async with engine.begin() as conn:
        await conn.execute(
            update(BackupRun)
            .where(BackupRun.id == run_id, BackupRun.status == "running")
            .values(
                status="ok",
                finished_at=created,
                file_name=str(header.get("file_name") or "") or None,
                size_bytes=counted.size,
                sha256=counted.digest.hexdigest(),
                records=sum(int(v) for v in header["tables"].values()),
                files=len(unpacked.uploads) + len(unpacked.files),
            )
        )


async def verify(settings: StorageSettings, engine: AsyncEngine, unpacked: _Unpacked) -> Report:
    report = Report()
    header, manifest = unpacked.header, unpacked.manifest
    async with engine.connect() as conn:
        report.tables = await _counts(conn)
        live = set(
            (
                await conn.scalars(
                    select(Attachment.storage_key).where(Attachment.status.in_(LIVE))
                )
            ).all()
        )
        every_key = set((await conn.scalars(select(Attachment.storage_key))).all())
        free_rows = (await conn.execute(select(FreeFile.storage_key, FreeFile.sha256))).all()

    expected_tables: dict[str, int] = header["tables"]
    for name in sorted(set(expected_tables) | set(report.tables)):
        if expected_tables.get(name) != report.tables.get(name):
            report.problems.append(
                f"table {name}: {expected_tables.get(name)} rows in the backup, "
                f"{report.tables.get(name)} restored"
            )

    uploads = FileStorage(settings.uploads_dir)
    free = FileStorage(settings.files_dir)
    cipher: Cipher = settings.cipher()
    for label, wanted, written, storage in (
        ("document", manifest["uploads"], unpacked.uploads, uploads),
        ("free file", manifest["files"], unpacked.files, free),
    ):
        if set(wanted) != set(written):
            report.problems.append(
                f"{label}s: {len(wanted)} in the manifest, {len(written)} in the backup"
            )
        for key, checksum in wanted.items():
            data = storage.read(key)
            if data is None or _sha256(data) != checksum:
                report.problems.append(f"{label} {key}: checksum differs after restore")
    report.uploads = len(unpacked.uploads)
    report.free_files = len(unpacked.files)

    report.missing_at_backup = list(manifest.get("missing_at_backup", []))
    for key in sorted(live - set(unpacked.uploads) - set(report.missing_at_backup)):
        report.problems.append(f"document {key}: its row is live but the file is missing")
    report.orphans = len(set(unpacked.uploads) - every_key)
    for key, checksum in free_rows:
        data = free.read(key)
        if data is None or _sha256(data) != checksum:
            report.problems.append(f"free file {key}: missing or not the file its row describes")

    for key in sorted(live & set(unpacked.uploads)):
        blob = uploads.read(key)
        try:
            cipher.decrypt(blob or b"", file_context(key))
        except DecryptionError:
            report.problems.append(f"document {key}: does not open with the data key")
        else:
            report.decrypted += 1
    async with engine.connect() as conn:
        await _open_sealed(conn, cipher, report)

    # A proof that opened nothing proves nothing (verifier slice 6, V2): the owner asked for
    # at least one document and one case description opened with the separately held key.
    if report.decrypted == 0:
        report.problems.append("nothing to prove: no document in the backup was opened")
    if report.sealed.get(CASE_TEXT, 0) == 0:
        report.problems.append("nothing to prove: no case description in the backup was opened")
    return report
