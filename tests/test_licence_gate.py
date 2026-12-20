"""AC-26: a service takes requests only after the OWNER verified its lawyer's licence;
«تنظیم دادخواست» is not offered. The database refuses what the panel refuses. Also: staff
invites and deactivation, which decide who the lawyer is."""

from datetime import date, timedelta

import pytest
from sqlalchemy import select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.bot.callbacks import Nav, Screen, StaffAct
from app.crypto import Cipher
from app.models import (
    AuditLog,
    LegalService,
    Provider,
    ProviderLicence,
    StaffInvite,
    StaffMember,
)
from app.persian import parse_jalali
from app.services import heartbeat, lawyers, legal_services
from app.services import staff as staff_service
from app.texts import fa
from tests.case_helpers import count, labels, last_sent, owner, rows, run_worker, s, staff
from tests.conftest import LAWYER_TG, OWNER_TG, MakeService, run_alembic
from tests.form_helpers import buttons
from tests.harness import FakeTelegram

NEW_LAWYER_TG = 900_020


async def new_lawyer(session: AsyncSession, valid_days: int = 365) -> Provider:
    return await lawyers.add_lawyer(
        session,
        name="وکیل تازه",
        licence_number="۱۲۳۴",
        issuing_body="کانون وکلای دادگستری",
        valid_until=date.today() + timedelta(days=valid_days),
    )


async def new_service(session: AsyncSession, provider_id: int) -> LegalService:
    service, created = await lawyers.set_service(
        session,
        code="review",
        title="بررسی قرارداد",
        description="بررسی قرارداد پیش از امضا.",
        out_of_scope="دعاوی دادگاه.",
        required_documents="متن قرارداد.",
        provider_id=provider_id,
    )
    assert created
    return service


def closed() -> str:
    from app.bot import form_screens as fs

    return fs.closed()[0]


async def open_panel(tg: FakeTelegram, telegram_id: int, act: StaffAct, id_: int = 0) -> None:
    await tg.press(telegram_id, s(act, id_))


async def test_full_path_from_cli_to_an_open_service(
    tg: FakeTelegram,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    """add-lawyer, set-service, invite, verify, activate: the manual path in the guide."""
    boss = await owner(session)
    provider = await new_lawyer(session)
    service = await new_service(session, provider.id)
    assert not service.is_active
    await tg.press(111, Nav(screen=Screen.REQUEST).pack())
    assert tg.last_screen().text == closed()

    # The OWNER sees what is missing and cannot activate yet.
    tg.clear()
    await open_panel(tg, OWNER_TG, StaffAct.SERVICE, service.id)
    detail = tg.last_screen().text or ""
    assert fa.GATE_LICENCE in detail
    assert fa.GATE_NOT_LINKED in detail
    await tap_label(tg, OWNER_TG, fa.BTN_ACTIVATE)
    assert tg.toasts()[-1] == fa.GATE_BLOCKED_TOAST
    assert not (await refreshed_service(session, service)).is_active

    # Invite link for the lawyer; a second account opens it.
    await open_panel(tg, OWNER_TG, StaffAct.PROVIDER, provider.id)
    await tap_label(tg, OWNER_TG, fa.BTN_INVITE_LAWYER)
    invite_text = tg.last_screen().text or ""
    assert "https://t.me/test_bot?start=inv_" in invite_text
    token = invite_text.split("start=inv_")[1].split("</code>")[0]
    [invite] = await rows(session, StaffInvite)
    assert token not in invite.token_sha256, "only the hash is stored"
    tg.clear()
    await tg.send_text(NEW_LAWYER_TG, f"/start inv_{token}")
    assert tg.texts() == [fa.INVITE_ACCEPTED.format(role=fa.ROLE_LABEL_ADMIN)]
    provider = await session.get(Provider, provider.id, populate_existing=True)  # type: ignore[assignment]
    assert provider is not None
    member = await session.get(StaffMember, provider.staff_member_id)
    assert member is not None
    assert member.role == "ADMIN"
    await run_worker(tg, sessionmaker, cipher)
    assert last_sent(tg, OWNER_TG).text.startswith("یک نفر با لینک دعوت به کارکنان پیوست.")

    # Used once only.
    tg.clear()
    await tg.send_text(NEW_LAWYER_TG + 1, f"/start inv_{token}")
    assert tg.texts() == [fa.INVITE_INVALID]

    # Verify the licence, then activate.
    licence = (await rows(session, ProviderLicence))[0]
    await open_panel(tg, OWNER_TG, StaffAct.PROVIDER, provider.id)
    await tap_label(tg, OWNER_TG, fa.BTN_VERIFY_LICENCE)
    assert (tg.last_screen().text or "").startswith("پروانهٔ این وکیل را تأیید می‌کنید؟")
    await tap_label(tg, OWNER_TG, fa.BTN_CONFIRM_VERIFY)
    assert tg.toasts()[-1] == fa.LICENCE_VERIFIED_TOAST
    licence = await session.get(ProviderLicence, licence.id, populate_existing=True)  # type: ignore[assignment]
    assert licence is not None
    assert (licence.status, licence.verified_by) == ("verified", boss.id)
    await open_panel(tg, OWNER_TG, StaffAct.SERVICE, service.id)
    await tap_label(tg, OWNER_TG, fa.BTN_ACTIVATE)
    assert tg.toasts()[-1] == fa.SERVICE_ACTIVATED_TOAST
    assert (await refreshed_service(session, service)).is_active
    tg.clear()
    await tg.press(111, Nav(screen=Screen.REQUEST).pack())
    assert (tg.last_screen().text or "").startswith("بررسی قرارداد")

    actions = [a.action for a in await rows(session, AuditLog)]
    for expected in (
        "provider.added",
        "service.created",
        "staff.invite_created",
        "staff.joined",
        "licence.verified",
        "service.activated",
    ):
        assert expected in actions


async def tap_label(tg: FakeTelegram, user_id: int, label: str) -> None:
    await tg.press(user_id, buttons(tg.last_screen().reply_markup)[label])


async def refreshed_service(session: AsyncSession, service: LegalService) -> LegalService:
    found = await session.get(LegalService, service.id, populate_existing=True)
    assert found is not None
    return found


async def test_revoking_the_licence_closes_the_service(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    service = await make_service()
    licence = (await rows(session, ProviderLicence))[0]
    await tg.press(OWNER_TG, s(StaffAct.REVOKE, licence.id))
    assert tg.last_screen().text == fa.REVOKE_CONFIRM
    await tap_label(tg, OWNER_TG, fa.BTN_CONFIRM_REVOKE)
    assert tg.toasts()[-1] == fa.LICENCE_REVOKED_TOAST
    assert not (await refreshed_service(session, service)).is_active
    tg.clear()
    await tg.press(111, Nav(screen=Screen.REQUEST).pack())
    assert tg.last_screen().text == closed()


async def test_deactivating_the_lawyer_closes_their_services(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    service = await make_service()
    lawyer_member = (await rows(session, StaffMember))[1]
    assert lawyer_member.role == "ADMIN"
    await tg.press(OWNER_TG, s(StaffAct.MEMBER, lawyer_member.id))
    assert "وکیل خدمت: وکیل آزمایشی" in (tg.last_screen().text or "")
    await tap_label(tg, OWNER_TG, fa.BTN_DEACTIVATE)
    await tap_label(tg, OWNER_TG, fa.BTN_CONFIRM_DEACTIVATE)
    assert tg.toasts()[-1] == fa.STAFF_DEACTIVATED_TOAST
    assert not (await refreshed_service(session, service)).is_active
    # The OWNER cannot be deactivated, not even with a forged button.
    boss = await owner(session)
    await tg.press(OWNER_TG, s(StaffAct.DEACTIVATE_YES, boss.id))
    assert tg.toasts()[-1] == fa.STAFF_STALE_TOAST
    assert (await session.get(StaffMember, boss.id, populate_existing=True)).is_active  # type: ignore[union-attr]


async def test_expired_licence_cannot_be_verified(tg: FakeTelegram, session: AsyncSession) -> None:
    await owner(session)
    await new_lawyer(session, valid_days=-1)
    licence = (await rows(session, ProviderLicence))[0]
    await tg.press(OWNER_TG, s(StaffAct.VERIFY_YES, licence.id))
    assert tg.toasts()[-1] == fa.VERIFY_EXPIRED_TOAST
    licence = await session.get(ProviderLicence, licence.id, populate_existing=True)  # type: ignore[assignment]
    assert licence is not None
    assert licence.status == "pending"


async def test_only_the_owner_verifies_in_the_service_layer(session: AsyncSession) -> None:
    await new_lawyer(session)
    licence = (await rows(session, ProviderLicence))[0]
    admin = await staff(session, LAWYER_TG, "ADMIN")
    now = heartbeat.now_utc()
    assert await lawyers.verify_licence(session, admin, licence.id, now) == "denied"


async def test_service_open_needs_an_active_linked_lawyer(
    make_service: MakeService, session: AsyncSession
) -> None:
    service = await make_service()
    now = heartbeat.now_utc()
    assert await legal_services.is_open(session, service, now)
    await session.execute(
        update(StaffMember).where(StaffMember.role == "ADMIN").values(is_active=False)
    )
    await session.commit()
    assert not await legal_services.is_open(session, service, now)


# The database itself
async def test_trigger_refuses_activation_without_a_verified_licence(
    session: AsyncSession,
) -> None:
    provider = await new_lawyer(session)
    service = await new_service(session, provider.id)
    with pytest.raises(IntegrityError, match="verified, valid licence"):
        await session.execute(
            update(LegalService).where(LegalService.id == service.id).values(is_active=True)
        )
    await session.rollback()


async def test_trigger_refuses_verification_by_anyone_but_the_owner(
    session: AsyncSession,
) -> None:
    await new_lawyer(session)
    admin = await staff(session, LAWYER_TG, "ADMIN")
    with pytest.raises(IntegrityError, match="only an active OWNER"):
        await session.execute(
            update(ProviderLicence).values(
                status="verified", verified_by=admin.id, verified_at=heartbeat.now_utc()
            )
        )
    await session.rollback()
    boss = await owner(session)
    # The OWNER passes the trigger; the CHECK still wants the time of verification.
    with pytest.raises(IntegrityError, match="verified_has_verifier"):
        await session.execute(
            update(ProviderLicence).values(status="verified", verified_by=boss.id)
        )
    await session.rollback()


async def test_petition_drafting_is_refused_everywhere(session: AsyncSession) -> None:
    provider = await new_lawyer(session)
    with pytest.raises(lawyers.InvalidInputError):
        await lawyers.set_service(
            session,
            code="petition",
            title="تنظیم دادخواست",
            description="x",
            out_of_scope="x",
            required_documents="x",
            provider_id=provider.id,
        )
    service = await new_service(session, provider.id)
    with pytest.raises(IntegrityError, match="no_petition_drafting"):
        await session.execute(
            update(LegalService)
            .where(LegalService.id == service.id)
            .values(description="شامل تنظیم دادخواست هم می‌شود.")
        )
    await session.rollback()
    problems = await lawyers.gate_problems(
        session,
        LegalService(title="تنظیم دادخواست", description="", provider_id=None),
        heartbeat.now_utc(),
    )
    assert problems == [lawyers.FORBIDDEN_TITLE, lawyers.NO_PROVIDER]


async def test_invites_expire_and_are_not_referrals(
    tg: FakeTelegram, session: AsyncSession
) -> None:
    boss = await owner(session)
    now = heartbeat.now_utc()
    invite = await staff_service.create_invite(session, boss, "OPERATOR", now)
    assert invite is not None
    await session.execute(update(StaffInvite).values(expires_at=now - timedelta(minutes=1)))
    await session.commit()
    await tg.send_text(NEW_LAWYER_TG, f"/start inv_{invite.token}")
    await tg.send_text(NEW_LAWYER_TG, "/start inv_forged-token-AAAAAAAAAAAAAAAAAAAAAA")
    assert tg.texts() == [fa.INVITE_INVALID, fa.INVITE_INVALID]
    assert await count(session, StaffMember) == 1
    from app.models import ReferralEvent

    assert await count(session, ReferralEvent) == 0
    # The OWNER using an invite stays OWNER.
    fresh = await staff_service.create_invite(session, boss, "ADMIN", now)
    assert fresh is not None
    tg.clear()
    await tg.send_text(OWNER_TG, f"/start inv_{fresh.token}")
    assert tg.texts() == [fa.INVITE_ALREADY_STAFF]


async def test_operator_invite_from_the_team_screen(
    tg: FakeTelegram, session: AsyncSession
) -> None:
    await owner(session)
    await tg.press(OWNER_TG, s(StaffAct.TEAM))
    assert labels(tg.last_screen().reply_markup)[0].startswith("مالک شمارهٔ")
    await tap_label(tg, OWNER_TG, fa.BTN_INVITE_OPERATOR)
    link = (tg.last_screen().text or "").split("<code>")[1].split("</code>")[0]
    await tg.send_text(NEW_LAWYER_TG, "/start " + link.split("start=")[1])
    member = (
        await session.scalars(select(StaffMember).where(StaffMember.role == "OPERATOR"))
    ).one()
    assert member.is_active


async def test_owner_sync_from_configuration(session: AsyncSession) -> None:
    first = await staff_service.sync_owner(session, OWNER_TG)
    assert (first.role, first.is_active) == ("OWNER", True)
    again = await staff_service.sync_owner(session, OWNER_TG)
    assert again.id == first.id
    replaced = await staff_service.sync_owner(session, OWNER_TG + 5)
    old = await session.get(StaffMember, first.id, populate_existing=True)
    assert old is not None
    assert not old.is_active
    assert replaced.role == "OWNER"
    assert "staff.owner_replaced" in [a.action for a in await rows(session, AuditLog)]


def test_jalali_dates_for_the_cli() -> None:
    assert parse_jalali("1405/09/29") == date(2026, 12, 20)
    assert parse_jalali("۱۴۰۳/۱۲/۳۰") == date(2025, 3, 20)  # leap year
    for wrong in ("1404/12/30", "1405/13/01", "1405-9", "x"):
        with pytest.raises(ValueError, match=r"Jalali|YYYY"):
            parse_jalali(wrong)


async def test_migration_turns_verified_by_nobody_into_pending(engine: AsyncEngine) -> None:
    """Slice 2 data: a licence «verified» with no verifier and an active service. After
    migration 0003 the licence waits for the OWNER and the service is off."""
    async with engine.begin() as conn:
        await conn.run_sync(run_alembic, "downgrade", "0002")
        await conn.execute(text("INSERT INTO providers (id, display_name) VALUES (1, 'p');"))
        await conn.execute(
            text(
                "INSERT INTO provider_licences (provider_id, licence_number, issuing_body,"
                " valid_until, status) VALUES (1, 'n', 'i', '2099-01-01', 'verified')"
            )
        )
        await conn.execute(
            text(
                "INSERT INTO services (code, title, description, out_of_scope,"
                " required_documents, provider_id, is_active)"
                " VALUES ('c', 't', 'd', 'o', 'r', 1, true)"
            )
        )
        await conn.run_sync(run_alembic, "upgrade", "head")
        status = await conn.scalar(text("SELECT status FROM provider_licences"))
        active = await conn.scalar(text("SELECT is_active FROM services"))
    assert (status, active) == ("pending", False)


VARIANTS = [
    "تنظیم\u200cدادخواست",  # ZWNJ
    "تنظيم دادخواست",  # Arabic yeh
    "تنظیم  دادخواست",  # two spaces
    "تنظیم\u00a0دادخواست",  # NBSP
    "تنظیـم دادخواست",  # tatweel
]


@pytest.mark.parametrize("variant", VARIANTS)
async def test_petition_ban_is_not_fooled_by_spelling(session: AsyncSession, variant: str) -> None:
    """Verifier F5: the same words written another way are refused too."""
    provider = await new_lawyer(session)
    with pytest.raises(lawyers.InvalidInputError):
        await lawyers.set_service(
            session,
            code="petition",
            title=f"خدمت {variant}",
            description="x",
            out_of_scope="x",
            required_documents="x",
            provider_id=provider.id,
        )
    service = await new_service(session, provider.id)
    with pytest.raises(IntegrityError, match="no_petition_drafting"):
        await session.execute(
            update(LegalService)
            .where(LegalService.id == service.id)
            .values(description=f"شامل {variant} هم می‌شود.")
        )
    await session.rollback()


async def test_ordinary_service_texts_pass_the_folded_ban(session: AsyncSession) -> None:
    provider = await new_lawyer(session)
    service = await new_service(session, provider.id)
    await session.execute(
        update(LegalService)
        .where(LegalService.id == service.id)
        .values(description="بررسی قرارداد؛ دادخواست تنظیم نمی‌شود و تنظیم قرارداد هم نه.")
    )
    await session.commit()


async def test_a_verified_licence_keeps_its_facts(
    make_service: MakeService, session: AsyncSession
) -> None:
    """Verifier F6: a later date or another lawyer needs a new licence and verification."""
    await make_service()
    licence_id = (await rows(session, ProviderLicence))[0].id
    other_id = (await new_lawyer(session)).id
    for change in (
        {"valid_until": date(2099, 1, 1)},
        {"provider_id": other_id},
        {"licence_number": "9999"},
        {"issuing_body": "مرجع دیگر"},
    ):
        with pytest.raises(IntegrityError, match="a verified licence does not change"):
            await session.execute(
                update(ProviderLicence).where(ProviderLicence.id == licence_id).values(**change)
            )
        await session.rollback()
    await session.execute(
        update(ProviderLicence).where(ProviderLicence.id == licence_id).values(status="revoked")
    )
    await session.commit()
