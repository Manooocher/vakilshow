"""Synthetic data holding every kind of encrypted value (app.backup.archive.SEALED), made
through the bot's own conversations, so the restore proof opens each kind at least once
(verifier slice 6, V20). Used by tests/test_backup.py and tests/proof_seed.py. Every name,
number and text is invented."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bot.callbacks import Nav, OfferAct, OfferButton, Screen
from app.crypto import Cipher
from app.models import Quote
from app.texts import fa
from tests.case_helpers import last_sent, run_worker, submitted, tap
from tests.form_helpers import buttons, fill_to_documents
from tests.harness import FakeTelegram
from tests.test_fulfilment import deliver, record_agreement, record_payment
from tests.test_information_request import ANSWER, ask
from tests.test_quotes import quote
from tests.test_support import open_ticket

PHONE = "+989120000000"


async def every_sealed_kind(
    tg: FakeTelegram,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
    first_user: int = 333,
) -> None:
    """One whole case and two people part-way. Needs an open service whose lawyer is
    tests.conftest.LAWYER_TG.

    - first_user: request with a document (case description, document name), an office
      question and its answer, a quote (scope) accepted with the phone shared, agreement,
      payment (reference), result (note), and a support ticket (message);
    - first_user + 1: a form left at the documents step (form draft);
    - first_user + 2: a support message typed but not sent (half-written input)."""
    person = first_user
    request = await submitted(tg, session, person)

    await ask(tg, request.id)
    await run_worker(tg, sessionmaker, cipher)
    await tg.press(person, buttons(last_sent(tg, person).reply_markup)[fa.BTN_ANSWER])
    await tg.send_text(person, ANSWER)
    await tap(tg, person, fa.BTN_SEND_ANSWER)

    await quote(tg, request.id)
    await run_worker(tg, sessionmaker, cipher)
    offer = (await session.scalars(select(Quote).where(Quote.request_id == request.id))).one()
    await tg.press(person, OfferButton(quote_id=offer.id, act=OfferAct.ACCEPT_YES).pack())
    await tg.send_contact(person, PHONE, contact_user_id=person)

    await record_agreement(tg, request.id, payment_first=True)
    await record_payment(tg, request.id)
    await deliver(tg, request.id)
    await open_ticket(tg, person)

    await fill_to_documents(tg, first_user + 1)

    writer = first_user + 2
    await tg.press(writer, Nav(screen=Screen.SUPPORT).pack())
    await tap(tg, writer, fa.BTN_NEW_TICKET)
    await tap(tg, writer, fa.CATEGORY_BOT)
    await tg.send_text(writer, "پیامی که هنوز فرستاده نشده است، برای آزمون.")
    await run_worker(tg, sessionmaker, cipher)
