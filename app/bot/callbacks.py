"""Callback data carries ids only (Telegram limit: 64 bytes)."""

import re
from enum import StrEnum
from typing import Annotated

from aiogram.filters.callback_data import CallbackData
from pydantic import Field

NONCE_PATTERN = re.compile(r"[A-Za-z0-9_-]{8}")


class Screen(StrEnum):
    HOME = "home"
    FILES = "files"
    REQUEST = "req"
    PRIVACY = "priv"


class Nav(CallbackData, prefix="m"):
    screen: Screen


# Database ids are positive bigints; anything outside is a forged or broken button.
type FileId = Annotated[int, Field(ge=1, le=2**63 - 1)]


class OpenFile(CallbackData, prefix="f"):
    file_id: FileId


class GetFile(CallbackData, prefix="g"):
    """nonce changes each time the file screen is drawn; it is the delivery idempotency key."""

    file_id: FileId
    nonce: str
