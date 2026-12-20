import hashlib
import io
import logging
from collections.abc import AsyncIterator, Iterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Protocol

import aiohttp
import pytest
import pytest_asyncio
from alembic import command
from alembic.config import Config
from sqlalchemy import delete, text
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.bot.dispatcher import build_bot, build_dispatcher
from app.config import Settings
from app.crypto import Cipher
from app.db import create_engine, create_sessionmaker
from app.logging import JsonFormatter
from app.models import Base, FreeFile, LegalService, Provider, ProviderLicence, StaffMember
from app.repositories import staff as staff_repo
from app.repositories import users as users_repo
from app.services.container import AppServices, build_services
from app.services.intake import Intake
from app.storage import FileStorage
from tests.harness import FakeTelegram, RecordingSession

ROOT = Path(__file__).resolve().parent.parent
TABLES = ", ".join(Base.metadata.tables)


def alembic_config(connection: Connection) -> Config:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.attributes["connection"] = connection
    return cfg


def run_alembic(connection: Connection, action: str, target: str) -> None:
    getattr(command, action)(alembic_config(connection), target)


@pytest.fixture(scope="session")
def settings() -> Settings:
    return Settings()


@pytest_asyncio.fixture(scope="session")
async def engine(settings: Settings) -> AsyncIterator[AsyncEngine]:
    engine = create_engine(settings)
    async with engine.begin() as conn:
        await conn.run_sync(run_alembic, "downgrade", "base")
        await conn.run_sync(run_alembic, "upgrade", "head")
    yield engine
    await engine.dispose()


@pytest.fixture(scope="session")
def sessionmaker(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return create_sessionmaker(engine)


@pytest_asyncio.fixture(autouse=True)
async def clean_database(engine: AsyncEngine) -> AsyncIterator[None]:
    yield
    async with engine.begin() as conn:
        await conn.execute(text(f"TRUNCATE {TABLES} RESTART IDENTITY CASCADE"))


@pytest_asyncio.fixture
async def session(sessionmaker: async_sessionmaker[AsyncSession]) -> AsyncIterator[AsyncSession]:
    async with sessionmaker() as session:
        yield session


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    async def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError("network access in tests")

    monkeypatch.setattr(aiohttp.ClientSession, "_request", refuse)


@pytest.fixture
def file_storage(tmp_path: Path) -> FileStorage:
    return FileStorage(tmp_path / "files")


@pytest.fixture
def cipher(settings: Settings) -> Cipher:
    return settings.cipher()


@pytest.fixture
def upload_storage(tmp_path: Path) -> FileStorage:
    return FileStorage(tmp_path / "uploads")


@pytest.fixture
def services(cipher: Cipher, upload_storage: FileStorage) -> AppServices:
    return build_services(cipher, upload_storage)


@pytest.fixture
def intake(services: AppServices) -> Intake:
    return services.intake


def make_tg(
    sessionmaker: async_sessionmaker[AsyncSession],
    file_storage: FileStorage,
    intake: Intake | AppServices,
) -> FakeTelegram:
    """A fresh bot and dispatcher on the same database, as after a restart."""
    if isinstance(intake, Intake):
        raise TypeError("pass the services fixture")
    recording = RecordingSession()
    bot = build_bot("123456:TEST-TOKEN-not-a-real-token-AAAAAAAAAAA", session=recording)
    return FakeTelegram(
        build_dispatcher(sessionmaker, file_storage, frozenset({"tg_channel", "ig_bio"}), intake),
        bot,
        recording,
    )


@pytest.fixture
def tg(
    sessionmaker: async_sessionmaker[AsyncSession], file_storage: FileStorage, services: AppServices
) -> FakeTelegram:
    return make_tg(sessionmaker, file_storage, services)


# Telegram ids of the staff that make_service creates.
OWNER_TG = 900_001
LAWYER_TG = 900_002


async def get_staff(session: AsyncSession, telegram_id: int, role: str) -> StaffMember:
    """The staff member with this Telegram id, created (active, with this role) if missing."""
    user = await users_repo.touch(session, telegram_id)
    member = await staff_repo.for_user(session, user.id)
    if member is None:
        member = StaffMember(user_id=user.id, role=role)
        session.add(member)
        await session.flush()
    return member


class MakeService(Protocol):
    async def __call__(
        self,
        code: str = ...,
        active: bool = ...,
        licence: str | None = ...,
        valid_days: int = ...,
        sample: bool = ...,
        title: str = ...,
        lawyer_tg: int = ...,
    ) -> LegalService: ...


@pytest_asyncio.fixture
async def make_service(session: AsyncSession) -> MakeService:
    """A legal service whose lawyer is an ADMIN (Telegram id lawyer_tg), with an OWNER
    (OWNER_TG) who verified the licence. licence=None leaves the lawyer without a licence.

    An active service goes through the licence gate as in production: it is switched on
    while the licence is verified and valid, then the licence is changed to what the test
    asks for (a licence that expired or was withdrawn after activation).
    """

    async def factory(
        code: str = "contract-review",
        active: bool = True,
        licence: str | None = "verified",
        valid_days: int = 30,
        sample: bool = False,
        title: str = "بررسی قرارداد ملکی پیش از امضا",
        lawyer_tg: int = LAWYER_TG,
    ) -> LegalService:
        owner = await get_staff(session, OWNER_TG, "OWNER")
        lawyer = await get_staff(session, lawyer_tg, "ADMIN")
        provider = Provider(
            display_name="وکیل آزمایشی", is_sample=sample, staff_member_id=lawyer.id
        )
        session.add(provider)
        await session.flush()
        today = date.today()
        record = ProviderLicence(
            provider_id=provider.id,
            licence_number="L-1",
            issuing_body="کانون",
            valid_until=today + timedelta(days=max(valid_days, 1) if active else valid_days),
            status="verified" if active else (licence or "pending"),
        )
        if record.status == "verified":
            record.verified_by = owner.id
            record.verified_at = datetime.now(UTC)
        session.add(record)
        await session.flush()  # before the service: its trigger looks for this licence
        service = LegalService(
            code=code,
            title=title,
            description="توضیح خدمت.",
            out_of_scope="دعاوی دادگاه.",
            required_documents="متن قرارداد.",
            provider_id=provider.id,
            is_active=active,
            is_sample=sample,
        )
        session.add(service)
        await session.flush()
        if licence is None:
            await session.execute(delete(ProviderLicence).where(ProviderLicence.id == record.id))
        elif active:
            # Time passing: a verified licence that has since expired. The database refuses
            # to change a verified licence's date (migration 0005), so the test switches the
            # trigger off for this one update; production code never does.
            await session.execute(
                text("ALTER TABLE provider_licences DISABLE TRIGGER provider_licences_verifier")
            )
            record.status = licence
            record.valid_until = today + timedelta(days=valid_days)
            await session.flush()
            await session.execute(
                text("ALTER TABLE provider_licences ENABLE TRIGGER provider_licences_verifier")
            )
        await session.commit()
        return service

    return factory


class MakeFile(Protocol):
    async def __call__(
        self, code: str = ..., title: str = ..., active: bool = ..., sample: bool = ...
    ) -> FreeFile: ...


PDF_BYTES = (ROOT / "samples" / "sample-1.pdf").read_bytes()


@pytest_asyncio.fixture
async def make_file(session: AsyncSession, file_storage: FileStorage) -> MakeFile:
    async def factory(
        code: str = "f1", title: str = "راهنمای نمونه", active: bool = True, sample: bool = False
    ) -> FreeFile:
        key = file_storage.save(PDF_BYTES)
        file = FreeFile(
            code=code,
            title=title,
            description="توضیح کوتاه فایل.",
            display_filename=f"{code}.pdf",
            mime_type="application/pdf",
            size_bytes=len(PDF_BYTES),
            sha256=hashlib.sha256(PDF_BYTES).hexdigest(),
            storage_key=key,
            is_active=active,
            is_sample=sample,
        )
        session.add(file)
        await session.commit()
        return file

    return factory


@pytest.fixture
def log_stream() -> Iterator[io.StringIO]:
    """Everything logged during the test, formatted as in production."""
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    old_level = root.level
    root.addHandler(handler)
    root.setLevel(logging.DEBUG)
    yield stream
    root.removeHandler(handler)
    root.setLevel(old_level)
