"""Structured JSON logging that cannot carry secrets or message text.

Rules:
- Application code logs with ``log_event(logger, "event.name", key=value)``. Values must be
  ints, bools, None or short identifier-like strings; anything else is replaced by "[dropped]".
  Free text (message text, file names, phone numbers) therefore never reaches the log.
- Records from libraries keep their message, but bot tokens and the configured secrets are
  redacted from it.
- Exceptions are rendered as type and stack frames only. Exception messages are dropped,
  because they can contain request URLs (with the bot token) or input values.
"""

import json
import logging
import re
import sys
import traceback
from datetime import UTC, datetime
from typing import Any, TextIO

TOKEN_PATTERN = re.compile(r"\d{5,15}:[A-Za-z0-9_-]{20,}")
# Strings in events must look like codes or type names: no spaces, no paths and no runs of
# 5+ digits (phone numbers). A Latin name would still pass, so callers pass only values from
# fixed sets (event codes, exception type names, source codes), never user input.
SAFE_STRING = re.compile(r"[A-Za-z0-9_.:-]{0,64}")
LONG_NUMBER = re.compile(r"\d{5,}")
EVENT_KEY = "event_fields"
REDACTED = "[redacted]"
DROPPED = "[dropped]"

_secrets: list[str] = []


def _redact(text: str) -> str:
    text = TOKEN_PATTERN.sub(REDACTED, text)
    for secret in _secrets:
        if secret:
            text = text.replace(secret, REDACTED)
    return text


def _safe_value(value: object) -> object:
    if value is None or isinstance(value, bool | int | float):
        return value
    if (
        isinstance(value, str)
        and SAFE_STRING.fullmatch(value)
        and not LONG_NUMBER.search(value)
        and not TOKEN_PATTERN.search(value)
    ):
        return value
    return DROPPED


def _render_exception(exc_info: Any) -> dict[str, Any]:
    exc_type, _exc, tb = exc_info
    frames = [f"{f.filename}:{f.lineno}:{f.name}" for f in traceback.extract_tb(tb)]
    return {"type": exc_type.__name__ if exc_type else None, "frames": frames[-15:]}


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
        }
        fields = getattr(record, EVENT_KEY, None)
        if isinstance(fields, dict):
            payload["event"] = _safe_value(record.msg)
            payload.update({str(k): _safe_value(v) for k, v in fields.items()})
        else:
            try:
                message = record.getMessage()
            except Exception:  # a broken format string must not break logging
                message = str(record.msg)
            payload["message"] = _redact(message)
        if record.exc_info:
            payload["exception"] = _render_exception(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def log_event(
    logger: logging.Logger,
    event: str,
    *,
    level: int = logging.INFO,
    exc_info: BaseException | None = None,
    **fields: object,
) -> None:
    logger.log(level, event, exc_info=exc_info, extra={EVENT_KEY: fields})


def configure_logging(
    level: str = "INFO", secrets: list[str] | None = None, *, stream: TextIO | None = None
) -> None:
    """JSON lines to stdout, or to `stream` (the CLI's export writes the page to stdout)."""
    _secrets[:] = [s for s in (secrets or []) if s]
    handler = logging.StreamHandler(stream or sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level)
    # Per-update timing lines add noise without value; keep warnings and errors.
    logging.getLogger("aiogram.event").setLevel(logging.WARNING)
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
