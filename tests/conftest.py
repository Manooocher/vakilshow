import hashlib
from collections.abc import AsyncIterator
from datetime import date, timedelta
from pathlib import Path
from typing import Protocol

import aiohttp
import pytest
import pytest_asyncio
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.bot.dispatcher import build_bot, build_dispatcher
from app.config import Settings
from app.crypto import Cipher
from app.db import create_engine, create_sessionmaker
from app.models import Base, FreeFile, LegalService, Provider, ProviderLicence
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
def intake(cipher: Cipher, upload_storage: FileStorage) -> Intake:
    return Intake(cipher, upload_storage)


def make_tg(
    sessionmaker: async_sessionmaker[AsyncSession], file_storage: FileStorage, intake: Intake
) -> FakeTelegram:
    """A fresh bot and dispatcher on the same database, as after a restart."""
    recording = RecordingSession()
    bot = build_bot("123456:TEST-TOKEN-not-a-real-token-AAAAAAAAAAA", session=recording)
    return FakeTelegram(
        build_dispatcher(sessionmaker, file_storage, frozenset({"tg_channel", "ig_bio"}), intake),
        bot,
        recording,
    )


@pytest.fixture
def tg(
    sessionmaker: async_sessionmaker[AsyncSession], file_storage: FileStorage, intake: Intake
) -> FakeTelegram:
    return make_tg(sessionmaker, file_storage, intake)


class MakeService(Protocol):
    async def __call__(
        self,
        code: str = ...,
        active: bool = ...,
        licence: str | None = ...,
        valid_days: int = ...,
        sample: bool = ...,
        title: str = ...,
    ) -> LegalService: ...


@pytest_asyncio.fixture
async def make_service(session: AsyncSession) -> MakeService:
    """A legal service with a lawyer. licence=None gives the lawyer no licence at all."""

    async def factory(
        code: str = "contract-review",
        active: bool = True,
        licence: str | None = "verified",
        valid_days: int = 30,
        sample: bool = False,
        title: str = "بررسی قرارداد ملکی پیش از امضا",
    ) -> LegalService:
        provider = Provider(display_name="وکیل آزمایشی", is_sample=sample)
        session.add(provider)
        await session.flush()
        if licence is not None:
            session.add(
                ProviderLicence(
                    provider_id=provider.id,
                    licence_number="L-1",
                    issuing_body="کانون",
                    valid_until=date.today() + timedelta(days=valid_days),
                    status=licence,
                )
            )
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
