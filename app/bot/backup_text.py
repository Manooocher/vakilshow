"""Words for backups, shared by the OWNER's panel and the alerts (flows.md, برش ۶)."""

from datetime import datetime

from app.persian import fa_digits, jalali_datetime
from app.texts import fa

REASONS = {
    "key": fa.BACKUP_REASON_KEY,
    "dump": fa.BACKUP_REASON_DUMP,
    "files": fa.BACKUP_REASON_FILES,
    "space": fa.BACKUP_REASON_SPACE,
    "other": fa.BACKUP_REASON_OTHER,
}
UNITS = ((1 << 30, "گیگابایت"), (1 << 20, "مگابایت"), (1 << 10, "کیلوبایت"))


def size(n_bytes: int) -> str:
    for unit, name in UNITS:
        if n_bytes >= unit:
            value = f"{n_bytes / unit:.1f}".removesuffix(".0").replace(".", "٫")
            return f"{fa_digits(value)} {name}"
    return f"{fa_digits(n_bytes)} بایت"


def reason(code: str | None) -> str:
    return REASONS.get(code or "other", fa.BACKUP_REASON_OTHER)


def last_good(when: datetime | None, n_bytes: int, records: int, files: int) -> str:
    if when is None:
        return fa.BACKUP_NEVER
    return fa.BACKUP_LAST.format(
        date=jalali_datetime(when),
        size=size(n_bytes),
        records=fa_digits(records),
        files=fa_digits(files),
    )
