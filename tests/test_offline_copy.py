"""AC-28: the offline copy of open cases (docs/ux/flows.md, ک۴۹-ک۵۰; continuity runbook).

Encrypted, opened by its own page with the password, OWNER only, sent daily when the list
changed, made by the CLI too, and every copy is in the access log.
"""

import argparse
import base64
import json
import logging
import shutil
from pathlib import Path

import pytest
from aiogram.methods import SendDocument
from cryptography.exceptions import InvalidTag
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import cli
from app.bot import offline_copy, worker
from app.bot.callbacks import StaffAct
from app.config import Settings
from app.crypto import Cipher
from app.models import AccessLog, OfflineCopy
from app.services import heartbeat
from app.services.container import AppServices
from app.texts import fa
from tests import offline_js_check
from tests.case_helpers import later, lawyer, owner, rows, s, staff, submitted, tap
from tests.conftest import LAWYER_TG, OWNER_TG, MakeService
from tests.form_helpers import buttons
from tests.harness import FakeTelegram

PASSWORD = "a long offline password"


def opened(page: bytes, password: str = PASSWORD) -> dict[str, list[list[str]]]:
    loaded: dict[str, list[list[str]]] = json.loads(
        offline_copy.decrypt(offline_copy.payload_of(page), password)
    )
    return loaded


async def downloaded(tg: FakeTelegram, document: SendDocument) -> bytes:
    data = document.document
    assert hasattr(data, "data"), "sent as an in-memory file"
    return bytes(data.data)


def test_the_page_holds_nothing_readable_and_opens_with_the_password() -> None:
    page = offline_copy.render(offline_js_check.ROWS, PASSWORD, heartbeat.now_utc())
    row = offline_js_check.ROWS[0]
    for secret in (row.code, row.phone or "", row.lawyer or "", "9121234567"):
        assert secret.encode() not in page
    payload = offline_copy.payload_of(page)
    assert payload["iter"] == 600_000
    assert len(base64.b64decode(str(payload["salt"]))) == 16
    content = opened(page)
    assert content["rows"][0][0] == row.code
    assert content["rows"][0][6] == row.phone
    with pytest.raises(InvalidTag):
        opened(page, "a wrong password!!")
    # Two copies of the same list differ (fresh salt and nonce) but have the same digest.
    again = offline_copy.render(offline_js_check.ROWS, PASSWORD, heartbeat.now_utc())
    assert offline_copy.payload_of(again)["data"] != payload["data"]
    assert offline_copy.digest(offline_js_check.ROWS, PASSWORD) == offline_copy.digest(
        offline_js_check.ROWS, PASSWORD
    )


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not in the test image")
def test_the_pages_own_script_decrypts_it() -> None:
    node = shutil.which("node")
    assert node is not None
    content, wrong = offline_js_check.run(node)
    assert content["rows"]
    assert wrong == "WRONG"


async def test_the_owner_gets_a_copy_from_the_panel(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession, services: AppServices
) -> None:
    await make_service()
    request = await submitted(tg, session)
    services.privacy.offline_password = PASSWORD
    await tg.send_text(OWNER_TG, "/staff")
    await tap(tg, OWNER_TG, fa.BTN_STAFF_PRIVACY)
    panel = tg.last_screen().text or ""
    assert fa.OFFLINE_STATE_NEVER in panel
    assert fa.RETENTION_UNSET in panel
    copy_button = buttons(tg.last_screen().reply_markup)[fa.BTN_OFFLINE_COPY]
    tg.clear()
    await tg.press(OWNER_TG, copy_button)
    [document] = tg.of_type(SendDocument)
    assert document.chat_id == OWNER_TG
    assert document.protect_content is not True, "the OWNER must be able to save it"
    assert (document.caption or "").startswith(fa.OFFLINE_COPY_CAPTION.split("\n")[0])
    assert tg.toasts() == [fa.OFFLINE_COPY_SENT_TOAST]
    content = opened(await downloaded(tg, document))
    assert [r[0] for r in content["rows"]] == [request.tracking_code]
    [copy] = await rows(session, OfflineCopy)
    assert (copy.trigger, copy.status, copy.open_count) == ("owner", "sent", 1)
    [entry] = [a for a in await rows(session, AccessLog) if a.target_type == "offline_copy"]
    assert (entry.actor, entry.target_id) == ("staff", copy.id)

    await tg.press(OWNER_TG, s(StaffAct.PRIVACY))
    assert "۱ درخواست" in (tg.last_screen().text or "")


async def test_without_a_password_there_is_no_copy(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    await make_service()
    await tg.send_text(OWNER_TG, "/staff")
    await tg.press(OWNER_TG, s(StaffAct.OFFLINE_COPY))
    assert tg.toasts()[-1] == fa.OFFLINE_COPY_UNSET_TOAST
    assert not tg.of_type(SendDocument)
    assert not list(await rows(session, OfflineCopy))


async def test_only_the_owner_reaches_the_privacy_panel(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession, services: AppServices
) -> None:
    await make_service()
    request = await submitted(tg, session)
    services.privacy.offline_password = PASSWORD
    await tg.send_text(LAWYER_TG, "/staff")
    tg.clear()
    for act, id_ in (
        (StaffAct.PRIVACY, 0),
        (StaffAct.ACCESS_LOG, 0),
        (StaffAct.CASE_ACCESS, request.id),
        (StaffAct.OFFLINE_COPY, 0),
    ):
        await tg.press(LAWYER_TG, s(act, id_))
    assert tg.toasts() == [fa.STAFF_ROLE_TOAST] * 4
    assert not tg.of_type(SendDocument)
    assert not list(await rows(session, OfflineCopy))


async def test_the_service_itself_refuses_other_roles(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession, services: AppServices
) -> None:
    """The handler's role gate is not the only check (CLAUDE.md; verifier slice 5, F2)."""
    await make_service()
    request = await submitted(tg, session)
    privacy = services.privacy
    operator = await staff(session, 900010, "OPERATOR")
    for member in (await lawyer(session), operator):
        assert await privacy.open_cases(session, member) is None
        assert await privacy.panel(session, member) is None
        assert await privacy.access_log(session, member) is None
        assert await privacy.access_log(session, member, request.id) is None
        assert await privacy.case_code(session, member, request.id) is None
    denied = [a for a in await rows(session, AccessLog) if a.target_type == "offline_copy"]
    assert [(a.result, a.staff_id) for a in denied] == [
        ("denied", (await lawyer(session)).id),
        ("denied", operator.id),
    ]
    # A deactivated OWNER is refused too.
    the_owner = await owner(session)
    assert await privacy.open_cases(session, the_owner) is not None
    the_owner.is_active = False
    await session.commit()
    assert await privacy.open_cases(session, the_owner) is None


async def test_the_daily_copy_goes_only_when_the_list_changed(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
    services: AppServices,
) -> None:
    await make_service()
    await submitted(tg, session)
    services.privacy.offline_password = PASSWORD

    async def hourly(now_days: float = 0) -> list[SendDocument]:
        tg.clear()
        await worker.run_once(
            tg.bot,
            sessionmaker,
            cipher,
            later(days=now_days),
            reminders_due=True,
            privacy=services.privacy,
        )
        return tg.of_type(SendDocument)

    [first] = await hourly()
    assert first.chat_id == OWNER_TG
    assert fa.OFFLINE_COPY_AUTO_NOTE.strip() in (first.caption or "")
    assert not await hourly(), "the same list is not sent again"
    await submitted(tg, session, 222)
    assert not await hourly(0.5), "changed, but a copy arrived less than a day ago"
    [second] = await hourly(1.1)
    assert len(opened(await downloaded(tg, second))["rows"]) == 2
    copies = await rows(session, OfflineCopy)
    assert [(c.trigger, c.status) for c in copies] == [("daily", "sent")] * 2
    entries = [a for a in await rows(session, AccessLog) if a.target_type == "offline_copy"]
    assert {(a.actor, a.staff_id) for a in entries} == {("bot", None)}


async def test_the_cli_writes_a_private_copy_and_logs_it(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    settings: Settings,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    await make_service()
    request = await submitted(tg, session)
    configured = settings.model_copy(update={"offline_copy_password": SecretStr(PASSWORD)})
    target = tmp_path / "copy.html"
    assert await cli.export_open_cases(configured, argparse.Namespace(path=str(target))) == 0
    assert target.stat().st_mode & 0o777 == 0o600
    assert [r[0] for r in opened(target.read_bytes())["rows"]] == [request.tracking_code]
    [copy] = await rows(session, OfflineCopy)
    assert copy.trigger == "server"
    [entry] = [a for a in await rows(session, AccessLog) if a.target_type == "offline_copy"]
    assert entry.actor == "server"
    assert "1 open request(s)" in capsys.readouterr().err

    unset = settings.model_copy(update={"offline_copy_password": None})
    assert await cli.export_open_cases(unset, argparse.Namespace(path=str(target))) == 1


def test_the_cli_export_to_stdout_holds_only_the_page(
    monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    """The runbook's `export-open-cases - > file`: log lines go to stderr (verifier F3)."""
    monkeypatch.setenv("OFFLINE_COPY_PASSWORD", PASSWORD)
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    try:
        assert cli.main(["export-open-cases", "-"]) == 0
    finally:
        root.handlers[:], root.level = handlers, level
    out, err = capfd.readouterr()
    assert out.startswith("<!DOCTYPE html>")
    assert out.rstrip().endswith("</html>")
    assert "offline_copy.made" in err


async def test_the_cli_retention_dry_run_changes_nothing(
    settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    assert await cli.retention(settings, argparse.Namespace(dry_run=True)) == 0
    out = capsys.readouterr().out
    assert "not set, so not erased: RETENTION_DRAFT_DAYS" in out
    assert out.strip().endswith("0 file(s)")


def test_a_short_offline_password_is_refused() -> None:
    with pytest.raises(ValueError, match="at least 12"):
        Settings(offline_copy_password=SecretStr("short"))


@pytest.mark.parametrize(
    ("uploads", "files"),
    [("/data/files", "/data/files"), ("/data/files/up", "/data/files"), ("/d", "/d/files")],
)
def test_uploads_and_free_files_must_be_separate_folders(uploads: str, files: str) -> None:
    """The retention sweep deletes unknown files in UPLOADS_DIR (verifier slice 5, F12)."""
    with pytest.raises(ValueError, match="separate folders"):
        Settings(uploads_dir=Path(uploads), files_dir=Path(files))
