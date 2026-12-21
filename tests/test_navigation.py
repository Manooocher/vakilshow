"""AC-02 (every menu button works) and AC-03 (main menu is reachable from every state)."""

import pytest
from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import EditMessageText, SendMessage
from aiogram.types import InlineKeyboardMarkup

from app.bot.callbacks import Nav, OpenFile, Screen
from app.bot.privacy_screens import privacy
from app.services.privacy import RetentionPolicy
from app.texts import fa
from tests.conftest import MakeFile
from tests.harness import FakeTelegram

HOME = Nav(screen=Screen.HOME).pack()
# The privacy page as shown while no retention period is set (the test configuration).
PRIVACY_TEXT = privacy(RetentionPolicy())[0]


def buttons(markup: object) -> dict[str, str]:
    assert isinstance(markup, InlineKeyboardMarkup)
    return {b.text: str(b.callback_data) for row in markup.inline_keyboard for b in row}


@pytest.mark.parametrize(
    ("button", "expected_text"),
    [
        (fa.BTN_FILES, fa.FILES_EMPTY),
        (fa.BTN_REQUEST, fa.REQUEST_CLOSED.format(contact=fa.OFFICE_CONTACT)),
        (fa.BTN_SUPPORT, fa.SUPPORT_HOME),
        (fa.BTN_PRIVACY, PRIVACY_TEXT),
    ],
)
async def test_each_menu_button_edits_to_its_screen_and_back_returns_home(
    tg: FakeTelegram, button: str, expected_text: str
) -> None:
    await tg.send_text(111, "/start")
    menu = buttons(tg.of_type(SendMessage)[0].reply_markup)
    tg.clear()

    await tg.press(111, menu[button])
    screen = tg.last_screen()
    assert isinstance(screen, EditMessageText), "navigation must edit, not send"
    assert screen.text == expected_text
    assert tg.toasts() == [None]

    tg.clear()
    # The support home (ش۱) leads back with «منوی اصلی»; the others with «بازگشت».
    way_back = buttons(screen.reply_markup)
    await tg.press(111, way_back.get(fa.BTN_BACK) or way_back[fa.BTN_MAIN_MENU])
    home = tg.last_screen()
    assert isinstance(home, EditMessageText)
    assert home.text == fa.MAIN_MENU
    assert set(buttons(home.reply_markup)) == {
        fa.BTN_FILES,
        fa.BTN_REQUEST,
        fa.BTN_MY_REQUESTS,
        fa.BTN_SUPPORT,
        fa.BTN_PRIVACY,
    }


async def test_file_screens_lead_back_home(tg: FakeTelegram, make_file: MakeFile) -> None:
    file = await make_file()
    await tg.press(111, Nav(screen=Screen.FILES).pack())
    listing = buttons(tg.last_screen().reply_markup)
    assert listing[fa.BTN_BACK] == HOME

    await tg.press(111, OpenFile(file_id=file.id).pack())
    detail = buttons(tg.last_screen().reply_markup)
    assert detail[fa.BTN_MAIN_MENU] == HOME
    assert detail[fa.BTN_BACK] == Nav(screen=Screen.FILES).pack()


@pytest.mark.parametrize("command", ["/menu", "/cancel", "/start"])
async def test_commands_always_show_the_menu(tg: FakeTelegram, command: str) -> None:
    await tg.press(111, Nav(screen=Screen.PRIVACY).pack())
    tg.clear()
    await tg.send_text(111, command)
    sent = tg.of_type(SendMessage)
    assert len(sent) == 1
    assert set(buttons(sent[0].reply_markup)) == {
        fa.BTN_FILES,
        fa.BTN_REQUEST,
        fa.BTN_MY_REQUESTS,
        fa.BTN_SUPPORT,
        fa.BTN_PRIVACY,
    }


async def test_cancel_with_nothing_in_progress_says_so(tg: FakeTelegram) -> None:
    await tg.send_text(111, "/cancel")
    assert tg.of_type(SendMessage)[0].text == fa.NOTHING_TO_CANCEL


async def test_privacy_command(tg: FakeTelegram) -> None:
    await tg.send_text(111, "/privacy")
    assert tg.of_type(SendMessage)[0].text == PRIVACY_TEXT


@pytest.mark.parametrize("data", ["m:old", "zz:1", "f:abc", "g:1:bad!", "g:1", "m:home:extra"])
async def test_expired_or_unknown_button_returns_to_menu(tg: FakeTelegram, data: str) -> None:
    await tg.press(111, data)
    assert tg.toasts() == [fa.EXPIRED_BUTTON_TOAST]
    assert tg.last_screen().text == fa.MAIN_MENU


async def test_double_tap_on_navigation_is_harmless(tg: FakeTelegram) -> None:
    await tg.press(111, Nav(screen=Screen.PRIVACY).pack())
    not_modified = TelegramBadRequest(
        method=EditMessageText(text="x"), message="Bad Request: message is not modified"
    )
    tg.session.failures[EditMessageText] = not_modified
    await tg.press(111, Nav(screen=Screen.PRIVACY).pack())
    assert tg.of_type(SendMessage) == []


async def test_screen_arrives_as_new_message_when_old_one_cannot_be_edited(
    tg: FakeTelegram,
) -> None:
    gone = TelegramBadRequest(
        method=EditMessageText(text="x"), message="Bad Request: message to edit not found"
    )
    tg.session.failures[EditMessageText] = gone
    await tg.press(111, HOME)
    sent = tg.of_type(SendMessage)
    assert len(sent) == 1
    assert sent[0].text == fa.MAIN_MENU


async def test_button_on_message_older_than_48_hours_sends_a_new_screen(
    tg: FakeTelegram,
) -> None:
    await tg.press(111, Nav(screen=Screen.FILES).pack(), accessible=False)
    assert tg.of_type(EditMessageText) == []
    sent = tg.of_type(SendMessage)
    assert len(sent) == 1
    assert sent[0].text == fa.FILES_EMPTY


async def test_free_text_is_answered_with_a_way_back(tg: FakeTelegram) -> None:
    await tg.send_text(111, "سلام، قراردادم را ببینید")
    sent = tg.of_type(SendMessage)
    assert sent[0].text == fa.UNKNOWN_TEXT
    assert buttons(sent[0].reply_markup) == {fa.BTN_MAIN_MENU: HOME}


async def test_photo_is_not_accepted_and_person_is_told(tg: FakeTelegram) -> None:
    await tg.send_photo(111)
    sent = tg.of_type(SendMessage)
    assert sent[0].text == fa.NON_TEXT_MESSAGE
    assert buttons(sent[0].reply_markup) == {fa.BTN_MAIN_MENU: HOME}
