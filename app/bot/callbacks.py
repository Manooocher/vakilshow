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
    SUPPORT = "sup"
    NEW_TICKET = "tnew"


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


# Slice 3 (docs/ux/flows.md, برش ۳)
class StaffAct(StrEnum):
    HOME = "h"
    QUEUE = "q"  # val: queue category
    CASE = "c"  # val: n = new protected message, e = edit this one
    DOC = "d"  # id: attachment
    ASK = "i"
    QUOTE = "p"
    REJECT = "x"
    REJECT_REASON = "xr"  # val: reason code
    REJECT_YES = "xy"  # val: reason code
    SEARCH = "k"
    TEAM = "t"
    INVITE = "ti"  # val: a, o or e
    MEMBER = "tm"
    DEACTIVATE = "tx"
    DEACTIVATE_YES = "txy"
    LAWYERS = "l"
    PROVIDER = "lp"
    VERIFY = "lv"  # id: licence
    VERIFY_YES = "lvy"
    REVOKE = "lr"
    REVOKE_YES = "lry"
    INVITE_LAWYER = "li"  # id: provider
    SERVICE = "ls"
    ACTIVATE = "la"
    DEACTIVATE_SERVICE = "ld"
    # Slice 4 (docs/ux/flows.md, برش ۴)
    AGREEMENT = "g"
    PAYMENT = "y"
    DELIVER = "v"
    CLOSE = "z"
    CLOSE_YES = "zy"
    STOP = "w"
    STOP_REASON = "wr"  # val: reason code
    STOP_YES = "wy"  # val: reason code
    SUPPORT = "u"  # val: queue name, or empty for the support menu
    TICKET = "uc"  # id: ticket; val: n = new protected message, e = edit this one
    TICKET_FILE = "ud"  # id: attachment
    TICKET_REPLY = "ur"
    TICKET_TAKE = "ua"
    TICKET_REFER = "uf"
    TICKET_REFER_YES = "ufy"
    TICKET_CLOSE = "ux"
    TICKET_CLOSE_YES = "uxy"
    # Slice 5 (docs/ux/flows.md, برش ۵), OWNER only
    PRIVACY = "pv"
    ACCESS_LOG = "pa"
    CASE_ACCESS = "pc"  # id: request
    OFFLINE_COPY = "po"
    BACKUP = "bk"


class Staff(CallbackData, prefix="s"):
    """A staff panel button. The service checks role and scope again on every press."""

    act: StaffAct
    id: Annotated[int, Field(ge=0, le=2**63 - 1)] = 0
    val: Annotated[str, Field(pattern=r"^[a-z_]{0,20}$")] = ""


class InputAct(StrEnum):
    CANCEL = "cx"
    SEND = "sd"
    REWRITE = "rw"
    BACK = "bk"
    DAYS = "dy"  # val: number of days
    # Slice 4
    DATE = "dt"  # val: t (today) or y (yesterday)
    PAY_FIRST = "pf"  # val: y or n
    CATEGORY = "ct"  # val: support category
    REQUEST = "rq"  # val: request id
    REVIEW = "rv"


class InputButton(CallbackData, prefix="in"):
    """A button of a typed input (question, quote, answer). input_id changes whenever a new
    input starts, so a button of an earlier one finds nothing."""

    input_id: DbId
    act: InputAct
    val: Annotated[str, Field(pattern=r"^[a-z0-9]{0,20}$")] = ""


INPUT_PREFIX = f"{InputButton.__prefix__}:"


class OpenAnswer(CallbackData, prefix="a"):
    info_id: DbId


class OfferAct(StrEnum):
    VIEW = "v"
    ACCEPT = "a"
    ACCEPT_YES = "ay"
    DECLINE = "r"
    DECLINE_YES = "ry"


class OfferButton(CallbackData, prefix="o"):
    quote_id: DbId
    act: OfferAct


# Slice 4: the customer's own request and support tickets
class CancelAct(StrEnum):
    CONFIRM = "c"
    YES = "y"


class CancelRequest(CallbackData, prefix="cn"):
    request_id: DbId
    act: CancelAct


class GetResult(CallbackData, prefix="rf"):
    request_id: DbId


class TicketAct(StrEnum):
    VIEW = "v"
    REPLY = "r"
    CLOSE = "x"
    CLOSE_YES = "xy"


class TicketButton(CallbackData, prefix="tk"):
    ticket_id: DbId
    act: TicketAct


class DeleteAct(StrEnum):
    ASK = "a"  # «حذف اطلاعات من»: show what deletion means, or why it is not possible
    YES = "y"  # «بله، اطلاعاتم حذف شود»


class DeleteData(CallbackData, prefix="dd"):
    """The person's deletion (ح۲-ح۵). uid and n are the account and the number of pending
    requests the confirm screen was drawn for: a stale button changes nothing."""

    act: DeleteAct
    uid: Annotated[int, Field(ge=0, le=2**63 - 1)] = 0
    n: Annotated[int, Field(ge=0, le=10_000)] = 0
