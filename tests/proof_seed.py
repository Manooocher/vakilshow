"""Synthetic data for the backup and restore proof (docs/runbooks/backup-restore.md, AC-20).

Not a test (pytest does not collect it). It drives the bot's own conversations, as the
tests do, against whatever database and folders the settings name, so the proof backs up
data made the same way people make it: requests with documents and photos, a support
ticket per person, a free file, and one more whole case and two people part-way, so every
kind of encrypted value is there for the restore check to open (tests/sealed_data.py).
Every name and text is invented.

    python -m tests.proof_seed [PEOPLE]
"""

import asyncio
import hashlib
import sys
from datetime import UTC, date, datetime, timedelta

from app.bot.callbacks import Nav, Screen
from app.bot.dispatcher import build_bot, build_dispatcher
from app.config import Settings, load
from app.db import create_engine, create_sessionmaker
from app.models import FreeFile, LegalService, Provider, ProviderLicence
from app.services.container import build_services
from app.storage import FileStorage
from app.texts import fa
from tests.conftest import LAWYER_TG, OWNER_TG, PDF_BYTES, get_staff
from tests.form_helpers import JPEG_BYTES, PNG_BYTES, fill_to_documents, press
from tests.harness import FakeTelegram, RecordingSession
from tests.sealed_data import every_sealed_kind

FIRST_PERSON = 7_000_001


async def seed(people: int) -> None:
    settings = load(Settings)
    engine = create_engine(settings)
    sessionmaker = create_sessionmaker(engine)
    async with sessionmaker() as session:
        owner = await get_staff(session, settings.owner_telegram_id or OWNER_TG, "OWNER")
        lawyer = await get_staff(session, LAWYER_TG, "ADMIN")
        provider = Provider(display_name="وکیل نمونهٔ آزمون", staff_member_id=lawyer.id)
        session.add(provider)
        await session.flush()
        session.add(
            ProviderLicence(
                provider_id=provider.id,
                licence_number="TEST-1",
                issuing_body="نهاد آزمایشی",
                valid_until=date.today() + timedelta(days=365),
                status="verified",
                verified_by=owner.id,
                verified_at=datetime.now(UTC),
            )
        )
        await session.flush()
        session.add(
            LegalService(
                code="contract-review",
                title="بررسی قرارداد ملکی پیش از امضا",
                description="خدمت آزمایشی.",
                out_of_scope="دعاوی دادگاه.",
                required_documents="متن قرارداد.",
                provider_id=provider.id,
                is_active=True,
            )
        )
        key = FileStorage(settings.files_dir).save(PDF_BYTES)
        session.add(
            FreeFile(
                code="sample-guide",
                title="راهنمای آزمایشی",
                description="فایل آزمایشی.",
                display_filename="guide.pdf",
                mime_type="application/pdf",
                size_bytes=len(PDF_BYTES),
                sha256=hashlib.sha256(PDF_BYTES).hexdigest(),
                storage_key=key,
                is_active=True,
            )
        )
        await session.commit()

    services = build_services(settings.cipher(), FileStorage(settings.uploads_dir))
    recording = RecordingSession()
    bot = build_bot("123456:TEST-TOKEN-not-a-real-token-AAAAAAAAAAA", session=recording)
    tg = FakeTelegram(
        build_dispatcher(sessionmaker, FileStorage(settings.files_dir), frozenset(), services),
        bot,
        recording,
    )
    for n in range(people):
        person = FIRST_PERSON + n
        await tg.send_text(person, "/start")
        await fill_to_documents(tg, person)
        # Different bytes per person, so every stored file is distinct.
        await tg.send_document(person, PDF_BYTES + f"\n%{n}\n".encode(), "c.pdf", f"d{n}")
        if n % 2 == 0:
            await tg.send_photo(person, JPEG_BYTES + bytes([n % 256]), unique_id=f"p{n}")
        if n % 3 == 0:
            await tg.send_document(person, PNG_BYTES, "page.png", f"g{n}")
        await press(tg, person, fa.BTN_CONTINUE)
        await press(tg, person, fa.BTN_SUBMIT)
        await tg.press(person, Nav(screen=Screen.SUPPORT).pack())
        await press(tg, person, fa.BTN_NEW_TICKET)
        await press(tg, person, fa.CATEGORY_BOT)
        await tg.send_text(person, f"پیام آزمایشی شمارهٔ {n} دربارهٔ کار با ربات.")
        await press(tg, person, fa.BTN_CONTINUE)
        await press(tg, person, fa.BTN_SEND_TICKET)
    async with sessionmaker() as session:
        await every_sealed_kind(
            tg, session, sessionmaker, settings.cipher(), first_user=FIRST_PERSON + people
        )
    await engine.dispose()
    print(f"seeded {people} people", file=sys.stderr)


if __name__ == "__main__":
    asyncio.run(seed(int(sys.argv[1]) if len(sys.argv) > 1 else 20))
