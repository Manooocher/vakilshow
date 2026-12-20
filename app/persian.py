from datetime import date, datetime
from zoneinfo import ZoneInfo

from app.texts import fa

_FA_DIGITS = str.maketrans("0123456789.", "۰۱۲۳۴۵۶۷۸۹٫")


def fa_digits(value: object) -> str:
    return str(value).translate(_FA_DIGITS)


def file_size(size_bytes: int) -> str:
    if size_bytes < 1024:
        return fa.SIZE_BYTES.format(n=fa_digits(size_bytes))
    if size_bytes < 1024 * 1024:
        return fa.SIZE_KB.format(n=fa_digits(round(size_bytes / 1024)))
    megabytes = round(size_bytes / (1024 * 1024), 1)
    text = f"{megabytes:.1f}".removesuffix(".0")
    return fa.SIZE_MB.format(n=fa_digits(text))


TEHRAN = ZoneInfo("Asia/Tehran")


def gregorian_to_jalali(gy: int, gm: int, gd: int) -> tuple[int, int, int]:
    """Arithmetic conversion (33-year cycle). Tests pin Nowruz 1399-1409 to the official dates."""
    days_before_month = (0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334)
    gy2 = gy + 1 if gm > 2 else gy
    days = (
        355666
        + 365 * gy
        + (gy2 + 3) // 4
        - (gy2 + 99) // 100
        + (gy2 + 399) // 400
        + gd
        + days_before_month[gm - 1]
    )
    jy = -1595 + 33 * (days // 12053)
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    if days < 186:
        return jy, 1 + days // 31, 1 + days % 31
    return jy, 7 + (days - 186) // 30, 1 + (days - 186) % 30


def tehran_today(now: datetime) -> date:
    return now.astimezone(TEHRAN).date()


def jalali_datetime(moment: datetime) -> str:
    """UTC timestamp shown as ۱۴۰۵/۰۹/۲۹، ساعت ۱۴:۳۰ in Tehran time (decisions.md, OD_D20)."""
    local = moment.astimezone(TEHRAN)
    jy, jm, jd = gregorian_to_jalali(local.year, local.month, local.day)
    return fa.DATETIME.format(
        date=fa_digits(f"{jy:04d}/{jm:02d}/{jd:02d}"), time=fa_digits(f"{local:%H:%M}")
    )


def jalali_to_gregorian(jy: int, jm: int, jd: int) -> date:
    """Inverse of gregorian_to_jalali. Raises ValueError for a day that does not exist."""
    if not (1 <= jm <= 12 and 1 <= jd <= 31) or (jm > 6 and jd > 30):
        raise ValueError("not a Jalali date")
    # Day number of 1 Farvardin of jy, found from its Gregorian neighbourhood (20-21 March).
    for march_day in (19, 20, 21, 22):
        candidate = date(jy + 621, 3, march_day)
        if gregorian_to_jalali(candidate.year, candidate.month, candidate.day) == (jy, 1, 1):
            break
    else:  # pragma: no cover - every year has a Nowruz
        raise ValueError("not a Jalali year")
    offset = (jm - 1) * 31 + jd - 1 if jm <= 7 else 186 + (jm - 7) * 30 + jd - 1
    result = date.fromordinal(candidate.toordinal() + offset)
    if gregorian_to_jalali(result.year, result.month, result.day) != (jy, jm, jd):
        raise ValueError("not a Jalali date")  # e.g. 30 Esfand of a common year
    return result


def parse_jalali(text: str) -> date:
    """Read 1405/09/29 (Latin, Persian or Arabic digits) as a Gregorian date."""
    parts = normalize_digits(text.strip()).replace("-", "/").split("/")
    if len(parts) != 3 or not all(p.isascii() and p.isdigit() for p in parts):
        raise ValueError("expected YYYY/MM/DD")
    jy, jm, jd = (int(p) for p in parts)
    return jalali_to_gregorian(jy, jm, jd)


def jalali_date(day: date) -> str:
    jy, jm, jd = gregorian_to_jalali(day.year, day.month, day.day)
    return fa_digits(f"{jy:04d}/{jm:02d}/{jd:02d}")


_TO_LATIN = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def normalize_digits(text: str) -> str:
    return text.translate(_TO_LATIN)


def amount(value: int) -> str:
    """15000000 → ۱۵٬۰۰۰٬۰۰۰ (Persian thousands separator)."""
    return fa_digits(f"{value:,}").replace(",", "٬")


def parse_amount(text: str) -> int | None:
    """A whole number typed with any digits and optional thousands separators; else None."""
    cleaned = normalize_digits(text.strip())
    for separator in (",", "٬", "،", " ", "\u200c", "_", "."):
        cleaned = cleaned.replace(separator, "")
    if not cleaned.isascii() or not cleaned.isdigit() or len(cleaned) > 15:
        return None
    return int(cleaned)
