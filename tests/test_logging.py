"""Logs carry ids and event names, never message text or tokens."""

import io
import json
import logging
from collections.abc import Iterator

import pytest

from app.logging import JsonFormatter, configure_logging, log_event
from tests.harness import FakeTelegram

TOKEN = "123456:TEST-TOKEN-not-a-real-token-AAAAAAAAAAA"
SECRET_TEXT = "شماره من ۰۹۱۲۱۲۳۴۵۶۷ است SECRET-MARKER"


@pytest.fixture
def captured() -> Iterator[io.StringIO]:
    configure_logging("DEBUG", secrets=[TOKEN])
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.addHandler(handler)
    yield stream
    root.removeHandler(handler)
    configure_logging("WARNING")


def test_log_event_drops_free_text(captured: io.StringIO) -> None:
    log_event(logging.getLogger("t"), "x.happened", user_id=5, note=SECRET_TEXT, code="tg_channel")
    line = json.loads(captured.getvalue())
    assert line["event"] == "x.happened"
    assert line["user_id"] == 5
    assert line["code"] == "tg_channel"
    assert line["note"] == "[dropped]"


@pytest.mark.parametrize(
    "value",
    ["09121234567", "/home/user/contract_ali.pdf", "Ali Rezaei", "۰۹۱۲۱۲۳۴۵۶۷", "user_09121234567"],
)
def test_log_event_drops_numbers_paths_and_spaces(captured: io.StringIO, value: str) -> None:
    log_event(logging.getLogger("t"), "x.happened", field=value)
    assert json.loads(captured.getvalue())["field"] == "[dropped]"


def test_library_messages_have_tokens_redacted(captured: io.StringIO) -> None:
    logging.getLogger("aiohttp.client").error(
        "request to https://api.telegram.org/bot%s/getUpdates failed", TOKEN
    )
    assert TOKEN not in captured.getvalue()
    assert "[redacted]" in captured.getvalue()


def test_exception_messages_are_not_logged(captured: io.StringIO) -> None:
    try:
        raise RuntimeError(f"failed for {TOKEN} with {SECRET_TEXT}")
    except RuntimeError as exc:
        log_event(logging.getLogger("t"), "boom", level=logging.ERROR, exc_info=exc)
    out = captured.getvalue()
    assert "RuntimeError" in out
    assert TOKEN not in out
    assert "SECRET-MARKER" not in out


async def test_conversation_leaves_no_text_in_logs(captured: io.StringIO, tg: FakeTelegram) -> None:
    await tg.send_text(111, "/start tg_channel")
    await tg.send_text(111, SECRET_TEXT)
    out = captured.getvalue()
    assert "user.started" in out
    assert "SECRET-MARKER" not in out
    assert "۰۹۱۲" not in out
    assert TOKEN not in out


async def test_handler_failure_logs_type_only_and_tells_the_person(
    captured: io.StringIO, tg: FakeTelegram, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.bot import privacy_screens
    from app.texts import fa

    def explode(*_: object) -> tuple[str, object]:
        raise RuntimeError(SECRET_TEXT)

    monkeypatch.setattr(privacy_screens, "privacy", explode)
    await tg.send_text(111, "/privacy")
    out = captured.getvalue()
    assert "update.failed" in out
    assert "RuntimeError" in out
    assert "SECRET-MARKER" not in out
    assert tg.texts()[-1] == fa.UNEXPECTED_ERROR
