"""Operator commands.

python -m app.cli seed-samples            add the sample files and sample service (idempotent)
python -m app.cli generate-key            print a new DATA_ENCRYPTION_KEY
python -m app.cli add-file --code C --title T --description D PATH.pdf
python -m app.cli check-config            list what blocks a production start
python -m app.cli add-lawyer --name N --licence-number L --issuer I --valid-until 1406/12/29
python -m app.cli add-licence --provider-id P --licence-number L --issuer I --valid-until 1407/12/29
                                          (a renewal; the OWNER verifies it in /staff)
python -m app.cli set-service --code C --provider-id P --title T --description D \
    --out-of-scope O --documents R      (creates it inactive; the OWNER activates it in /staff)
python -m app.cli retention [--dry-run]   run the retention clean-up now (or only count)
python -m app.cli export-open-cases PATH  write the encrypted offline copy of open cases
                                          (PATH - writes to standard output)
Backups: backup-keygen, backup, backup-list, backup-read NAME, restore, backup-restored
(see app/backup/commands.py and docs/runbooks/backup-restore.md)
"""

import argparse
import asyncio
import os
import sys
import tempfile
from pathlib import Path

from app.backup import commands as backup_commands
from app.bot import offline_copy
from app.config import CoreSettings, RestoreSettings, Settings, StorageSettings, load
from app.crypto import generate_key
from app.db import create_engine, create_sessionmaker
from app.logging import configure_logging
from app.persian import parse_jalali, tehran_today
from app.repositories import catalog as catalog_repo
from app.services import catalog, heartbeat, lawyers, legal_services
from app.services.container import AppServices, build_services, retention_policy
from app.startup_checks import production_problems
from app.storage import FileStorage
from app.texts import fa

SAMPLES_DIR = Path(__file__).resolve().parent.parent / "samples"
SAMPLES = [
    ("sample-1", "sample-1.pdf", fa.SAMPLE_1_TITLE, 1),
    ("sample-2", "sample-2.pdf", fa.SAMPLE_2_TITLE, 2),
]


async def seed_samples(settings: CoreSettings) -> int:
    engine = create_engine(settings)
    storage = FileStorage(settings.files_dir)
    try:
        async with create_sessionmaker(engine)() as session:
            for code, filename, title, order in SAMPLES:
                if await catalog_repo.get_by_code(session, code) is not None:
                    print(f"{code}: already present")
                    continue
                data = await asyncio.to_thread((SAMPLES_DIR / filename).read_bytes)
                await catalog.add_file(
                    session,
                    storage,
                    code=code,
                    title=title,
                    description=fa.SAMPLE_DESCRIPTION,
                    filename=filename,
                    data=data,
                    is_sample=True,
                    sort_order=order,
                )
                print(f"{code}: added")
            today = tehran_today(heartbeat.now_utc())
            added = await legal_services.seed_sample(session, today)
            print(
                f"{legal_services.SAMPLE_SERVICE_CODE}: {'added' if added else 'already present'}"
            )
    finally:
        await engine.dispose()
    return 0


async def add_file(settings: CoreSettings, args: argparse.Namespace) -> int:
    path = Path(args.path)
    engine = create_engine(settings)
    try:
        async with create_sessionmaker(engine)() as session:
            file = await catalog.add_file(
                session,
                FileStorage(settings.files_dir),
                code=args.code,
                title=args.title,
                description=args.description,
                filename=path.name,
                data=await asyncio.to_thread(path.read_bytes),
                is_active=not args.inactive,
                sort_order=args.sort_order,
            )
    except catalog.InvalidFileError as exc:
        print(f"rejected: {exc}", file=sys.stderr)
        return 2
    finally:
        await engine.dispose()
    print(f"added file id={file.id}")
    return 0


EXPIRED_LICENCE = "rejected: --valid-until has passed; an expired licence cannot be verified"


async def add_lawyer(settings: CoreSettings, args: argparse.Namespace) -> int:
    try:
        valid_until = parse_jalali(args.valid_until)
    except ValueError:
        print("rejected: --valid-until must be a Jalali date such as 1406/12/29", file=sys.stderr)
        return 2
    if valid_until < tehran_today(heartbeat.now_utc()):
        print(EXPIRED_LICENCE, file=sys.stderr)
        return 2
    engine = create_engine(settings)
    try:
        async with create_sessionmaker(engine)() as session:
            provider = await lawyers.add_lawyer(
                session,
                name=args.name,
                licence_number=args.licence_number,
                issuing_body=args.issuer,
                valid_until=valid_until,
            )
    except lawyers.InvalidInputError as exc:
        print(f"rejected: {exc}", file=sys.stderr)
        return 2
    finally:
        await engine.dispose()
    print(f"added lawyer id={provider.id}; the licence waits for the OWNER to verify it")
    return 0


async def add_licence(settings: CoreSettings, args: argparse.Namespace) -> int:
    try:
        valid_until = parse_jalali(args.valid_until)
    except ValueError:
        print("rejected: --valid-until must be a Jalali date such as 1407/12/29", file=sys.stderr)
        return 2
    if valid_until < tehran_today(heartbeat.now_utc()):
        print(EXPIRED_LICENCE, file=sys.stderr)
        return 2
    engine = create_engine(settings)
    try:
        async with create_sessionmaker(engine)() as session:
            licence = await lawyers.add_licence(
                session,
                provider_id=args.provider_id,
                licence_number=args.licence_number,
                issuing_body=args.issuer,
                valid_until=valid_until,
            )
    except lawyers.InvalidInputError as exc:
        print(f"rejected: {exc}", file=sys.stderr)
        return 2
    finally:
        await engine.dispose()
    print(f"added licence id={licence.id} (pending: verify it in /staff)")
    return 0


async def set_service(settings: CoreSettings, args: argparse.Namespace) -> int:
    engine = create_engine(settings)
    try:
        async with create_sessionmaker(engine)() as session:
            service, created = await lawyers.set_service(
                session,
                code=args.code,
                title=args.title,
                description=args.description,
                out_of_scope=args.out_of_scope,
                required_documents=args.documents,
                provider_id=args.provider_id,
                sort_order=args.sort_order,
            )
    except lawyers.InvalidInputError as exc:
        print(f"rejected: {exc}", file=sys.stderr)
        return 2
    finally:
        await engine.dispose()
    state = "active" if service.is_active else "inactive"
    print(f"{'created' if created else 'updated'} service id={service.id} ({state})")
    return 0


def _services(settings: Settings) -> AppServices:
    offline = settings.offline_copy_password
    return build_services(
        settings.cipher(),
        FileStorage(settings.uploads_dir),
        retention_policy(settings),
        offline_password=None if offline is None else offline.get_secret_value(),
    )


async def retention(settings: Settings, args: argparse.Namespace) -> int:
    unset = settings.retention_unset()
    if unset:
        print(f"not set, so not erased: {', '.join(unset)}")
    engine = create_engine(settings)
    try:
        counts = await _services(settings).privacy.sweep(
            create_sessionmaker(engine), heartbeat.now_utc(), dry_run=args.dry_run
        )
    finally:
        await engine.dispose()
    verb = "would erase" if args.dry_run else "erased"
    print(
        f"{verb}: {counts.drafts} draft(s), {counts.requests} request(s), "
        f"{counts.tickets} ticket(s), {counts.inputs} unfinished input(s), {counts.files} file(s)"
    )
    return 0


def _write_private(target: Path, data: bytes) -> None:
    """Only the server's user can read the result, whatever was at `target` before: a new
    file (mode 0600) is written beside it and renamed over it, so an existing readable file
    is replaced, not reused, and a symlink is replaced, not followed (security review,
    slice 6, F5)."""
    descriptor, temporary = tempfile.mkstemp(dir=target.parent, prefix=".offline-")
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, target)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


async def export_open_cases(settings: Settings, args: argparse.Namespace) -> int:
    privacy = _services(settings).privacy
    password = privacy.offline_password
    if password is None:
        print("OFFLINE_COPY_PASSWORD is not set", file=sys.stderr)
        return 1
    now = heartbeat.now_utc()
    engine = create_engine(settings)
    try:
        async with create_sessionmaker(engine)() as session:
            rows = await privacy.open_cases(session, "server")
            if rows is None:  # only a staff reader can be refused
                return 1
            page = await asyncio.to_thread(offline_copy.render, rows, password, now)
            if args.path == "-":
                sys.stdout.buffer.write(page)
                sys.stdout.flush()
            else:
                await asyncio.to_thread(_write_private, Path(args.path), page)
            await privacy.record_offline_copy(
                session,
                trigger="server",
                staff_id=None,
                open_count=len(rows),
                digest=await asyncio.to_thread(offline_copy.digest, rows, password),
                sent=True,
            )
    finally:
        await engine.dispose()
    print(f"{len(rows)} open request(s)", file=sys.stderr)
    return 0


async def check_config(settings: CoreSettings) -> int:
    engine = create_engine(settings)
    try:
        async with create_sessionmaker(engine)() as session:
            problems = await production_problems(settings, session)
    finally:
        await engine.dispose()
    for problem in problems:
        print(f"- {problem}")
    print("ready for production" if not problems else f"{len(problems)} item(s) block production")
    return 1 if problems else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("seed-samples")
    sub.add_parser("check-config")
    sub.add_parser("generate-key")
    add = sub.add_parser("add-file")
    add.add_argument("--code", required=True)
    add.add_argument("--title", required=True)
    add.add_argument("--description", required=True)
    add.add_argument("--sort-order", type=int, default=0)
    add.add_argument("--inactive", action="store_true")
    add.add_argument("path")
    lawyer = sub.add_parser("add-lawyer")
    lawyer.add_argument("--name", required=True)
    lawyer.add_argument("--licence-number", required=True)
    lawyer.add_argument("--issuer", required=True)
    lawyer.add_argument("--valid-until", required=True, help="Jalali date, e.g. 1406/12/29")
    renew = sub.add_parser("add-licence")
    renew.add_argument("--provider-id", type=int, required=True)
    renew.add_argument("--licence-number", required=True)
    renew.add_argument("--issuer", required=True)
    renew.add_argument("--valid-until", required=True, help="Jalali date, e.g. 1407/12/29")
    service = sub.add_parser("set-service")
    service.add_argument("--code", required=True)
    service.add_argument("--provider-id", type=int, required=True)
    service.add_argument("--title", required=True)
    service.add_argument("--description", required=True)
    service.add_argument("--out-of-scope", required=True)
    service.add_argument("--documents", required=True)
    service.add_argument("--sort-order", type=int, default=0)
    sweep = sub.add_parser("retention")
    sweep.add_argument("--dry-run", action="store_true")
    export = sub.add_parser("export-open-cases")
    export.add_argument("path")
    sub.add_parser("backup-keygen")
    sub.add_parser("backup")
    sub.add_parser("backup-list")
    read = sub.add_parser("backup-read")
    read.add_argument("name")
    marked = sub.add_parser("backup-restored")
    marked.add_argument("name")
    marked.add_argument("result", choices=("ok", "failed"))
    restore = sub.add_parser("restore")
    restore.add_argument("--from", dest="source", default="-")
    args = parser.parse_args(argv)
    if args.command == "generate-key":
        # Needs no settings: it is how the first key is made.
        print(generate_key())
        return 0
    if args.command == "backup-keygen":
        return backup_commands.keygen()

    if args.command == "restore":
        restoring = load(RestoreSettings)
        configure_logging(restoring.log_level, secrets=restoring.secrets(), stream=sys.stderr)
        return backup_commands.run_restore(restoring, args.source)

    if args.command in ("backup", "backup-list", "backup-read", "backup-restored"):
        # backup-read writes the file to stdout: log lines go to stderr.
        storage = load(StorageSettings)
        configure_logging(storage.log_level, secrets=storage.secrets(), stream=sys.stderr)
        if args.command == "backup":
            return asyncio.run(backup_commands.backup(storage))
        if args.command == "backup-list":
            return asyncio.run(backup_commands.backup_list(storage))
        if args.command == "backup-read":
            return backup_commands.read(storage, args.name)
        return asyncio.run(backup_commands.restored(storage, args.name, args.result))

    if args.command in ("retention", "export-open-cases"):
        # These read encrypted data, so they need the key (and the offline password).
        full = load(Settings)
        # The export may write the page to stdout: log lines go to stderr so it stays intact.
        configure_logging(full.log_level, secrets=full.secrets(), stream=sys.stderr)
        if args.command == "retention":
            return asyncio.run(retention(full, args))
        return asyncio.run(export_open_cases(full, args))

    settings = load(CoreSettings)
    configure_logging(
        settings.log_level,
        secrets=settings.secrets(),
    )
    if args.command == "seed-samples":
        return asyncio.run(seed_samples(settings))
    if args.command == "add-file":
        return asyncio.run(add_file(settings, args))
    if args.command == "add-lawyer":
        return asyncio.run(add_lawyer(settings, args))
    if args.command == "add-licence":
        return asyncio.run(add_licence(settings, args))
    if args.command == "set-service":
        return asyncio.run(set_service(settings, args))
    return asyncio.run(check_config(settings))


if __name__ == "__main__":
    sys.exit(main())
