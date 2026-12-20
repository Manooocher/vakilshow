import hashlib
from collections.abc import AsyncIterator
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
from app.db import create_engine, create_sessionmaker
from app.models import FreeFile
from app.storage import FileStorage
from tests.harness import FakeTelegram, RecordingSession

ROOT = Path(__file__).resolve().parent.parent
TABLES = "users, referral_events, free_files, file_deliveries, service_heartbeats"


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
def tg(sessionmaker: async_sessionmaker[AsyncSession], file_storage: FileStorage) -> FakeTelegram:
    recording = RecordingSession()
    bot = build_bot("123456:TEST-TOKEN-not-a-real-token-AAAAAAAAAAA", session=recording)
    return FakeTelegram(
        build_dispatcher(sessionmaker, file_storage, frozenset({"tg_channel", "ig_bio"})),
        bot,
        recording,
    )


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
