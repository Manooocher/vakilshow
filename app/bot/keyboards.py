import secrets
from collections.abc import Sequence

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.bot.callbacks import GetFile, Nav, OpenFile, Screen
from app.models import FreeFile
from app.texts import fa


def _button(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data)


def _nav(text: str, screen: Screen) -> InlineKeyboardButton:
    return _button(text, Nav(screen=screen).pack())


def main_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [_nav(fa.BTN_FILES, Screen.FILES)],
            [_nav(fa.BTN_REQUEST, Screen.REQUEST)],
            [_nav(fa.BTN_PRIVACY, Screen.PRIVACY)],
        ]
    )


def back_to(screen: Screen) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[_nav(fa.BTN_BACK, screen)]])


def to_main_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[_nav(fa.BTN_MAIN_MENU, Screen.HOME)]])


def files_list(files: Sequence[FreeFile]) -> InlineKeyboardMarkup:
    rows = [[_button(f.title, OpenFile(file_id=f.id).pack())] for f in files]
    rows.append([_nav(fa.BTN_BACK, Screen.HOME)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def new_nonce() -> str:
    return secrets.token_urlsafe(6)  # 8 characters from [A-Za-z0-9_-]


def file_detail(file_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [_button(fa.BTN_GET_FILE, GetFile(file_id=file_id, nonce=new_nonce()).pack())],
            [_nav(fa.BTN_BACK, Screen.FILES), _nav(fa.BTN_MAIN_MENU, Screen.HOME)],
        ]
    )


def after_file() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[_nav(fa.BTN_FILES, Screen.FILES), _nav(fa.BTN_MAIN_MENU, Screen.HOME)]]
    )


def send_failed(file_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [_button(fa.BTN_RETRY, OpenFile(file_id=file_id).pack())],
            [_nav(fa.BTN_MAIN_MENU, Screen.HOME)],
        ]
    )
