"""Conversation rules from CLAUDE.md that can be checked mechanically."""

import hashlib
import re

from aiogram.types import InlineKeyboardMarkup

from app.bot import keyboards as kb
from app.bot.callbacks import (
    InputAct,
    InputButton,
    OfferAct,
    OfferButton,
    OpenAnswer,
    Screen,
    Staff,
    StaffAct,
)
from app.models import FreeFile
from app.persian import fa_digits, file_size
from app.texts import fa

PERSIAN_START = re.compile(r"[\u0600-\u06FF]")
MISSING_ZWNJ = re.compile(r"(?<![\w\u200c])(?:ن?می) (?=[\u0600-\u06FF])")


def constants() -> dict[str, str]:
    return {k: v for k, v in vars(fa).items() if isinstance(v, str) and not k.startswith("_")}


# Codes stand alone on their line inside <code>, so one tap copies them (CLAUDE.md).
CODE_LINE = re.compile(r"<code>[^<]+</code>")
# Values inserted into other texts, not shown as lines of their own.
INLINE_VALUES = {"FILE_KIND_PDF", "OFFICE_CONTACT"}


class _Placeholder(dict[str, str]):
    """Fills every {field} with a Persian word, so the test sees what the person sees."""

    def __missing__(self, key: str) -> str:
        return "CODE1234" if key == "code" else "نمونه"


def test_every_line_starts_with_a_persian_word() -> None:
    for name, value in constants().items():
        if name in INLINE_VALUES:
            continue
        for line in value.format_map(_Placeholder()).splitlines():
            if line and not CODE_LINE.fullmatch(line):
                assert PERSIAN_START.match(line), f"{name}: {line!r}"


def test_codes_stand_alone_in_code_tags() -> None:
    for name, value in constants().items():
        for line in value.splitlines():
            if "{code}" in line and "<code>" in line:
                assert line == "<code>{code}</code>", name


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
        kb.intro(big_id),
        kb.draft_found(big_id, 6),
        kb.form_step(
            big_id,
            6,
            options=[("partnership", "x")],
            extra=[
                kb.continue_row(big_id, 6),
                kb.submit_row(big_id, 6),
                *kb.remove_rows(big_id, 6, [big_id] * 10),
            ],
        ),
        kb.discard_confirm(big_id, 6, restart=True),
        kb.discard_confirm(big_id, 6, restart=False),
        kb.service_closed_on_submit(big_id, 6),
        kb.after_submit(),
        kb.my_requests([(big_id, "x")], (big_id, 6)),
        kb.request_detail(),
        kb.request_detail(big_id, big_id),
    ]
    for markup in markups:
        for data in all_callback_data(markup):
            assert 1 <= len(data.encode()) <= 64, data


def test_slice3_callback_data_fits_at_its_largest() -> None:
    """Every staff, input and offer button with the largest id and longest value."""
    largest = 2**63 - 1
    packed = [Staff(act=act, id=largest, val="z" * 16).pack() for act in StaffAct]
    packed += [InputButton(input_id=largest, act=act, val="9" * 8).pack() for act in InputAct]
    packed += [OfferButton(quote_id=largest, act=act).pack() for act in OfferAct]
    packed.append(OpenAnswer(info_id=largest).pack())
    for data in packed:
        assert len(data.encode()) <= 64, data


# SHA-256 of INTAKE_TERMS for each consent version recorded in consent_records.
TERMS_SHA256 = {1: "90283c76ff80cff70da6d65566f62d0f2ee6ae6fa83d5ecce7019ed2a0fef15a"}


def test_terms_version_changes_with_the_terms_text() -> None:
    """Consent is recorded as (intake_terms, TERMS_VERSION). New wording needs a new version,
    so a consent to the old text is never counted as consent to the new one."""
    from app.services.intake import TERMS_VERSION

    digest = hashlib.sha256(fa.INTAKE_TERMS.encode()).hexdigest()
    assert TERMS_SHA256.get(TERMS_VERSION) == digest, (
        "INTAKE_TERMS changed: raise TERMS_VERSION in app/services/intake.py "
        "and add the new hash to TERMS_SHA256"
    )


def test_review_fits_the_longest_plain_description() -> None:
    """Room for 2000 Persian letters next to the terms; longer terms would shorten what the
    review shows of the description."""
    from app.bot.form_screens import MESSAGE_LIMIT, utf16_length
    from app.services.intake import MAX_DESCRIPTION

    frame = utf16_length(fa.REVIEW.format_map(_Placeholder()))
    room_for_service_title = 200
    assert (
        frame + utf16_length(fa.INTAKE_TERMS) + MAX_DESCRIPTION + room_for_service_title
        <= MESSAGE_LIMIT
    )
