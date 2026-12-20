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
