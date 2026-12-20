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
    MY_REQUESTS = "mine"
    PRIVACY = "priv"


class Nav(CallbackData, prefix="m"):
    screen: Screen


# Database ids are positive bigints; anything outside is a forged or broken button.
type DbId = Annotated[int, Field(ge=1, le=2**63 - 1)]
type FileId = DbId


class OpenFile(CallbackData, prefix="f"):
    file_id: FileId


class GetFile(CallbackData, prefix="g"):
    """nonce changes each time the file screen is drawn; it is the delivery idempotency key."""

    file_id: FileId
    nonce: str


class StartForm(CallbackData, prefix="rs"):
    service_id: DbId


class FormAction(StrEnum):
    CHOOSE = "ch"
    NEXT = "nx"
    BACK = "bk"
    SHOW = "sh"
    RESUME = "go"
    MENU = "mn"
    CANCEL = "cx"
    CANCEL_YES = "cy"
    CANCEL_NO = "cn"
    RESTART = "rs"
    RESTART_YES = "ry"
    REMOVE = "rm"
    SUBMIT = "sb"


class Form(CallbackData, prefix="r"):
    """A button inside the form. draft_id and step let the service refuse a button that
    belongs to another draft or another step; value is a choice code or a document id."""

    draft_id: DbId
    step: Annotated[int, Field(ge=1, le=6)]
    action: FormAction
    value: Annotated[str, Field(pattern=r"^[a-z0-9]{0,20}$")] = ""


# Prefixes of the buttons that belong to the form; any other button closes it.
FORM_PREFIXES = (f"{Form.__prefix__}:", f"{StartForm.__prefix__}:")


class ViewRequest(CallbackData, prefix="q"):
    request_id: DbId
