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
"""

import argparse
import asyncio
import sys
from pathlib import Path

from app.config import CoreSettings, load
from app.crypto import generate_key
from app.db import create_engine, create_sessionmaker
from app.logging import configure_logging
from app.persian import parse_jalali, tehran_today
from app.repositories import catalog as catalog_repo
from app.services import catalog, heartbeat, lawyers, legal_services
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
    args = parser.parse_args(argv)
    if args.command == "generate-key":
        # Needs no settings: it is how the first key is made.
        print(generate_key())
        return 0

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
