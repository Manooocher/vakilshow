"""AC-27: no paid file can exist in the bot; files are free; no card-to-card instructions."""

import re
from pathlib import Path

from app.bot.dispatcher import ALLOWED_UPDATES
from app.models import FreeFile
from app.texts import fa

PAYMENT_WORDS = re.compile(r"قیمت|تومان|ریال|کارت|پرداخت|شماره حساب|شبا")
CARD_NUMBER = re.compile(r"(?:\d[ -]?){16}|(?:[۰-۹][ -]?){16}")


APP_DIR = Path(__file__).resolve().parents[1] / "app"


def test_catalogue_has_no_price_or_payment_columns() -> None:
    columns = set(FreeFile.__table__.columns.keys())
    assert not columns & {"price", "amount", "currency", "is_free", "is_paid"}


def test_file_screens_mention_no_price_or_payment() -> None:
    file_texts = [
        fa.FILES_LIST,
        fa.FILES_EMPTY,
        fa.FILE_DETAIL,
        fa.FILE_SENT,
        fa.FILE_SEND_FAILED,
        fa.FILE_SENDING_TOAST,
        fa.FILE_ALREADY_SENT_TOAST,
        fa.FILE_UNAVAILABLE_TOAST,
        fa.BTN_FILES,
        fa.BTN_GET_FILE,
    ]
    for text in file_texts:
        assert not PAYMENT_WORDS.search(text), text


def test_no_text_contains_a_card_number() -> None:
    for name, value in vars(fa).items():
        if isinstance(value, str) and not name.startswith("_"):
            assert not CARD_NUMBER.search(value), name


def test_bot_has_no_payment_path() -> None:
    """No invoice is ever sent and payment updates are not even requested from Telegram."""
    assert not {"pre_checkout_query", "shipping_query", "purchased_paid_media"} & set(
        ALLOWED_UPDATES
    )
    source = "\n".join(p.read_text(encoding="utf-8") for p in APP_DIR.rglob("*.py"))
    payment_api = re.compile(
        r"invoice|pre_checkout|successful_payment|LabeledPrice|\bXTR\b", re.IGNORECASE
    )
    assert payment_api.findall(source) == []
