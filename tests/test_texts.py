"""Conversation rules from CLAUDE.md that can be checked mechanically."""

import re

from aiogram.types import InlineKeyboardMarkup

from app.bot import keyboards as kb
from app.bot.callbacks import Screen
from app.models import FreeFile
from app.persian import fa_digits, file_size
from app.texts import fa

PERSIAN_START = re.compile(r"[\u0600-\u06FF]")
MISSING_ZWNJ = re.compile(r"(?<![\w\u200c])(?:ن?می) (?=[\u0600-\u06FF])")


def constants() -> dict[str, str]:
    return {k: v for k, v in vars(fa).items() if isinstance(v, str) and not k.startswith("_")}


def test_every_line_starts_with_a_persian_word() -> None:
    for name, value in constants().items():
        if name in {"FILE_KIND_PDF"}:
            continue
        for line in value.format(
            title="عنوان", description="توضیح", kind="PDF", size="۱", n="۱"
        ).splitlines():
            if line:
                assert PERSIAN_START.match(line), f"{name}: {line!r}"


def test_zwnj_after_mi_prefix() -> None:
    for name, value in constants().items():
        assert not MISSING_ZWNJ.search(value), name


def test_no_promises_of_outcome_or_time() -> None:
    forbidden = re.compile(
        r"تضمین|قطعاً|حتماً|ساعت آینده|ظرف .* (روز|ساعت)|محرمانگی کامل|کاملاً محرمانه"
    )
    for name, value in constants().items():
        assert not forbidden.search(value), name


def test_persian_digits_and_sizes() -> None:
    assert fa_digits(2026) == "۲۰۲۶"
    assert file_size(640) == "۶۴۰ بایت"
    assert file_size(128 * 1024) == "۱۲۸ کیلوبایت"
    assert file_size(int(1.5 * 1024 * 1024)) == "۱٫۵ مگابایت"
    assert file_size(2 * 1024 * 1024) == "۲ مگابایت"


def all_callback_data(markup: InlineKeyboardMarkup) -> list[str]:
    return [str(b.callback_data) for row in markup.inline_keyboard for b in row]


def test_callback_data_fits_telegram_limit() -> None:
    big_id = 2**62
    file = FreeFile(id=big_id, title="t")
    markups = [
        kb.main_menu(),
        kb.back_to(Screen.PRIVACY),
        kb.to_main_menu(),
        kb.files_list([file]),
        kb.file_detail(big_id),
        kb.after_file(),
        kb.send_failed(big_id),
    ]
    for markup in markups:
        for data in all_callback_data(markup):
            assert 1 <= len(data.encode()) <= 64, data
