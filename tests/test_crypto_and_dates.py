"""Encryption at rest, the encryption key setting, and Jalali dates in Tehran time."""

from datetime import UTC, date, datetime

import pytest
from pydantic import SecretStr

from app.config import Settings, load
from app.crypto import Cipher, DecryptionError, decode_key, generate_key
from app.persian import gregorian_to_jalali, jalali_datetime


@pytest.fixture
def cipher() -> Cipher:
    return Cipher(decode_key(generate_key()), key_id=3)


def test_round_trip_and_header(cipher: Cipher) -> None:
    blob = cipher.encrypt("متن محرمانه".encode(), "ctx:1")
    assert blob[:2] == bytes([1, 3]), "format version and key id lead the blob"
    assert "متن محرمانه".encode() not in blob
    assert cipher.decrypt_text(blob, "ctx:1") == "متن محرمانه"


def test_each_encryption_uses_a_new_nonce(cipher: Cipher) -> None:
    assert cipher.encrypt(b"same", "c") != cipher.encrypt(b"same", "c")


def test_blob_does_not_open_in_another_context(cipher: Cipher) -> None:
    """A blob copied into another row or file does not decrypt there."""
    blob = cipher.encrypt(b"answers of user 1", "form_drafts.answers:1:1")
    with pytest.raises(DecryptionError):
        cipher.decrypt(blob, "form_drafts.answers:2:1")


@pytest.mark.parametrize("position", [0, 1, 5, 20, -1])
def test_tampering_is_detected(cipher: Cipher, position: int) -> None:
    blob = bytearray(cipher.encrypt(b"contract", "c"))
    blob[position] ^= 0x01
    with pytest.raises(DecryptionError):
        cipher.decrypt(bytes(blob), "c")


def test_other_key_cannot_decrypt(cipher: Cipher) -> None:
    other = Cipher(decode_key(generate_key()), key_id=3)
    with pytest.raises(DecryptionError):
        other.decrypt(cipher.encrypt(b"x", "c"), "c")


@pytest.mark.parametrize("bad", ["", "not-base64!!", "c2hvcnQ=", generate_key() + "AAAA"])
def test_bad_keys_are_refused(bad: str) -> None:
    with pytest.raises(ValueError, match=r"base64|32 bytes"):
        decode_key(bad)


def test_missing_or_bad_key_stops_the_bot_without_echo(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATA_ENCRYPTION_KEY")
    with pytest.raises(SystemExit, match=r"DATA_ENCRYPTION_KEY \(missing\)"):
        load(Settings)
    monkeypatch.setenv("DATA_ENCRYPTION_KEY", "my-secret-but-wrong")
    with pytest.raises(SystemExit) as exc:
        load(Settings)
    assert "DATA_ENCRYPTION_KEY (value_error)" in str(exc.value)
    assert "my-secret-but-wrong" not in str(exc.value)


def test_key_is_a_secret(settings: Settings) -> None:
    key = settings.data_encryption_key.get_secret_value()
    assert key not in repr(settings)
    assert key in settings.secrets(), "the log filter redacts it"
    assert isinstance(settings.data_encryption_key, SecretStr)


@pytest.mark.parametrize(
    ("gregorian", "jalali"),
    [
        # Nowruz, the first day of each year, from the official calendar.
        (date(2020, 3, 20), (1399, 1, 1)),
        (date(2021, 3, 21), (1400, 1, 1)),
        (date(2022, 3, 21), (1401, 1, 1)),
        (date(2023, 3, 21), (1402, 1, 1)),
        (date(2024, 3, 20), (1403, 1, 1)),
        (date(2025, 3, 21), (1404, 1, 1)),
        (date(2026, 3, 21), (1405, 1, 1)),
        (date(2027, 3, 21), (1406, 1, 1)),
        (date(2028, 3, 20), (1407, 1, 1)),
        (date(2029, 3, 20), (1408, 1, 1)),
        (date(2030, 3, 21), (1409, 1, 1)),
        # Last days of a leap year and of a common year.
        (date(2025, 3, 20), (1403, 12, 30)),
        (date(2024, 3, 19), (1402, 12, 29)),
        # The first day of month 7 (months 1-6 have 31 days, 7-11 have 30).
        (date(2026, 9, 23), (1405, 7, 1)),
        # docs/decisions.md: 1405/09/29 = 2026-12-20.
        (date(2026, 12, 20), (1405, 9, 29)),
    ],
)
def test_gregorian_to_jalali(gregorian: date, jalali: tuple[int, int, int]) -> None:
    assert gregorian_to_jalali(gregorian.year, gregorian.month, gregorian.day) == jalali


def test_datetime_is_shown_in_tehran_time() -> None:
    assert jalali_datetime(datetime(2026, 12, 20, 11, 0, tzinfo=UTC)) == "۱۴۰۵/۰۹/۲۹، ساعت ۱۴:۳۰"
    # 21:00 UTC is already the next day in Tehran (UTC+3:30).
    assert jalali_datetime(datetime(2026, 12, 20, 21, 0, tzinfo=UTC)) == "۱۴۰۵/۰۹/۳۰، ساعت ۰۰:۳۰"
