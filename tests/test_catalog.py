"""Adding files: only real PDFs; seeding the two samples is repeatable."""

from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app import cli
from app.config import Settings
from app.models import FreeFile
from app.repositories import catalog as catalog_repo
from app.services import catalog
from app.storage import FileStorage
from tests.conftest import PDF_BYTES

JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 100


@pytest.mark.parametrize(
    ("filename", "data"),
    [
        ("contract.pdf", JPEG),  # wrong content behind a .pdf name
        ("contract.exe", PDF_BYTES),  # right content, wrong extension
        ("contract.pdf", b""),
        ("contract.pdf", b"%PDF-1.4 truncated without end marker"),
    ],
)
def test_invalid_files_are_rejected(filename: str, data: bytes) -> None:
    with pytest.raises(catalog.InvalidFileError):
        catalog.validate_pdf(filename, data)


def test_oversized_file_is_rejected() -> None:
    big = b"%PDF-" + b"0" * catalog.MAX_FREE_FILE_BYTES + b"%%EOF"
    with pytest.raises(catalog.InvalidFileError):
        catalog.validate_pdf("big.pdf", big)


async def test_add_file_stores_under_random_name(
    session: AsyncSession, file_storage: FileStorage
) -> None:
    file = await catalog.add_file(
        session,
        file_storage,
        code="guide",
        title="راهنما",
        description="توضیح",
        filename="../../etc/passwd.pdf",
        data=PDF_BYTES,
    )
    assert file.storage_key != file.display_filename
    assert len(file.storage_key) == 32
    assert file_storage.read(file.storage_key) == PDF_BYTES
    with pytest.raises(catalog.InvalidFileError):
        await catalog.add_file(
            session,
            file_storage,
            code="guide",
            title="x",
            description="y",
            filename="a.pdf",
            data=PDF_BYTES,
        )


async def test_seed_samples_is_idempotent_and_marks_samples(
    settings: Settings, session: AsyncSession, tmp_path: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert await cli.seed_samples(settings) == 0
    assert await cli.seed_samples(settings) == 0
    files = (await session.scalars(select(FreeFile).order_by(FreeFile.sort_order))).all()
    assert [f.code for f in files] == ["sample-1", "sample-2"]
    assert all(f.is_sample and f.is_active for f in files)
    assert all("بدون محتوای حقوقی" in f.title for f in files)


def stored_files(root: Path) -> list[Path]:
    return [p for p in root.rglob("*") if p.is_file()]


@pytest.mark.parametrize(
    ("code", "title", "description"),
    [
        ("ok", "قیمت ۵۰ هزار تومان", "توضیح"),
        ("ok", "راهنما", "واریز به کارت 6037-9911-1234-5678"),
        ("ok", "راهنما", "شماره ۶۰۳۷۹۹۱۱۱۲۳۴۵۶۷۸"),
        ("ok", "", "توضیح"),
        ("ok", "ع" * 129, "توضیح"),
        ("Bad Code", "راهنما", "توضیح"),
    ],
)
async def test_catalogue_rejects_prices_payment_and_bad_fields(
    session: AsyncSession, tmp_path: Path, code: str, title: str, description: str
) -> None:
    """AC-27: no price or card number can reach the bot through the free-file catalogue."""
    storage = FileStorage(tmp_path / "files")
    with pytest.raises(catalog.InvalidFileError):
        await catalog.add_file(
            session,
            storage,
            code=code,
            title=title,
            description=description,
            filename="a.pdf",
            data=PDF_BYTES,
        )
    assert stored_files(tmp_path) == []
    assert (await session.scalars(select(FreeFile))).all() == []


async def test_failed_insert_leaves_no_file_on_disk(
    session: AsyncSession, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two operators adding the same code at once: the loser's file must not stay on disk."""
    storage = FileStorage(tmp_path / "files")
    fields = {"title": "الف", "description": "", "filename": "a.pdf", "data": PDF_BYTES}
    await catalog.add_file(session, storage, code="a", **fields)  # type: ignore[arg-type]

    async def not_found(*args: object) -> None:
        return None

    monkeypatch.setattr(catalog_repo, "get_by_code", not_found)  # simulate the race
    with pytest.raises(IntegrityError):
        await catalog.add_file(session, storage, code="a", **fields)  # type: ignore[arg-type]
    assert len(stored_files(tmp_path)) == 1
