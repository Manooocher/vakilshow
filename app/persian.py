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
