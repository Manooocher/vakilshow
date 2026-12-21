"""Slice 5 screens: privacy and deletion for the person (ح۱-ح۵), and the OWNER's privacy
panel, access log and offline copy (ک۴۶-ک۵۰). Texts live in app/texts/fa.py."""

from collections.abc import Sequence
from datetime import datetime
from html import escape

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.bot import backup_text
from app.bot.callbacks import DeleteAct, DeleteData, Nav, Screen, StaffAct
from app.bot.case_screens import ROLE_LABELS, staff_button
from app.persian import fa_digits, jalali_datetime
from app.repositories.privacy import AccessRow
from app.services.backups import BackupPanel
from app.services.privacy import Blocked, Confirm, PanelView, RetentionPolicy
from app.texts import fa

type Rendered = tuple[str, InlineKeyboardMarkup | None]


def _b(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data)


def _nav(text: str, screen: Screen) -> InlineKeyboardButton:
    return _b(text, Nav(screen=screen).pack())


def _markup(*rows: list[InlineKeyboardButton]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[row for row in rows if row])


def days(value: int | None) -> str:
    return fa.RETENTION_UNSET if value is None else fa.RETENTION_DAYS.format(n=fa_digits(value))


# The person


def privacy(policy: RetentionPolicy) -> Rendered:
    text = fa.PRIVACY.format(
        draft=days(policy.draft_days),
        finished=days(policy.finished_days),
        ticket=days(policy.ticket_days),
    )
    return text, _markup(
        [_b(fa.BTN_DELETE_MY_DATA, DeleteData(act=DeleteAct.ASK).pack())],
        [_nav(fa.BTN_BACK, Screen.HOME)],
    )


def delete_confirm(confirm: Confirm) -> Rendered:
    pending = (
        ""
        if confirm.pending == 0
        else fa.DELETE_CONFIRM_PENDING.format(n=fa_digits(confirm.pending))
    )
    yes = DeleteData(act=DeleteAct.YES, uid=confirm.user_id, n=confirm.pending).pack()
    return fa.DELETE_CONFIRM.format(pending=pending), _markup(
        [_b(fa.BTN_CONFIRM_DELETE, yes)], [_nav(fa.BTN_BACK, Screen.PRIVACY)]
    )


def delete_blocked(blocked: Blocked) -> Rendered:
    codes = "\n".join(f"<code>{escape(code)}</code>" for code in blocked.codes)
    return fa.DELETE_BLOCKED.format(codes=codes), _markup(
        [_nav(fa.BTN_SUPPORT, Screen.SUPPORT)], [_nav(fa.BTN_BACK, Screen.PRIVACY)]
    )


def delete_staff_refused() -> Rendered:
    return fa.DELETE_STAFF_REFUSED, _markup([_nav(fa.BTN_BACK, Screen.PRIVACY)])


def delete_done(cancelled: int) -> Rendered:
    extra = "" if cancelled == 0 else fa.DELETE_DONE_CANCELLED.format(n=fa_digits(cancelled))
    return fa.DELETE_DONE.format(cancelled=extra), _markup([_nav(fa.BTN_MAIN_MENU, Screen.HOME)])


# The OWNER


def _home_row() -> list[InlineKeyboardButton]:
    return [staff_button(fa.BTN_STAFF_HOME, StaffAct.HOME)]


def panel(view: PanelView) -> Rendered:
    if not view.offline_configured:
        offline = fa.OFFLINE_STATE_UNSET
    elif view.offline_last is None:
        offline = fa.OFFLINE_STATE_NEVER
    else:
        offline = fa.OFFLINE_STATE_LAST.format(
            date=jalali_datetime(view.offline_last[0]), n=fa_digits(view.offline_last[1])
        )
    last = view.last_run
    text = fa.PRIVACY_PANEL.format(
        draft=days(view.policy.draft_days),
        finished=days(view.policy.finished_days),
        ticket=days(view.policy.ticket_days),
        last_run=fa.PRIVACY_PANEL_NEVER
        if last is None or last.finished_at is None
        else jalali_datetime(last.finished_at),
        drafts=fa_digits(view.totals["drafts"]),
        requests=fa_digits(view.totals["requests"]),
        tickets=fa_digits(view.totals["tickets"]),
        files=fa_digits(view.totals["files"]),
        people=fa_digits(view.people),
        offline=offline,
    )
    return text, _markup(
        [staff_button(fa.BTN_ACCESS_LOG, StaffAct.ACCESS_LOG)],
        [staff_button(fa.BTN_OFFLINE_COPY, StaffAct.OFFLINE_COPY)],
        _home_row(),
    )


WHAT = {
    ("request", "shown"): fa.ACCESS_WHAT_CASE,
    ("request", "denied"): fa.ACCESS_WHAT_CASE_DENIED,
    ("ticket", "shown"): fa.ACCESS_WHAT_TICKET,
    ("ticket", "denied"): fa.ACCESS_WHAT_TICKET_DENIED,
    ("document", "sent"): fa.ACCESS_WHAT_DOCUMENT,
    ("document", "denied"): fa.ACCESS_WHAT_DOCUMENT_DENIED,
    ("document", "failed"): fa.ACCESS_WHAT_DOCUMENT_FAILED,
    ("ticket_file", "sent"): fa.ACCESS_WHAT_TICKET_FILE,
    ("ticket_file", "denied"): fa.ACCESS_WHAT_DOCUMENT_DENIED,
    ("ticket_file", "failed"): fa.ACCESS_WHAT_DOCUMENT_FAILED,
}


def _who(row: AccessRow) -> str:
    if row.actor == "bot":
        return fa.ACCESS_WHO_BOT
    if row.actor == "server":
        return fa.ACCESS_WHO_SERVER
    return fa.ACCESS_WHO.format(
        role=ROLE_LABELS.get(row.role or "", ""), n=fa_digits(row.staff_id or 0)
    )


def entry(row: AccessRow) -> str:
    if row.kind == "offline_copy":
        what = fa.ACCESS_WHAT_OFFLINE.format(n=fa_digits(row.count or 0))
    else:
        what = WHAT.get((row.kind, row.result), "")
    who, when = _who(row), jalali_datetime(row.occurred_at)
    if row.code is None:
        return fa.ACCESS_ENTRY.format(who=who, date=when, what=what)
    return fa.ACCESS_ENTRY_CODE.format(who=who, date=when, what=what, code=escape(row.code))


def _entries(rows: Sequence[AccessRow]) -> str:
    return "\n\n".join(entry(row) for row in rows) if rows else fa.ACCESS_EMPTY


def access_log(rows: Sequence[AccessRow]) -> Rendered:
    return fa.ACCESS_LOG.format(entries=_entries(rows)), _markup(
        [staff_button(fa.BTN_BACK, StaffAct.PRIVACY)], _home_row()
    )


def case_access(code: str, request_id: int, rows: Sequence[AccessRow]) -> Rendered:
    return fa.CASE_ACCESS_LOG.format(code=escape(code), entries=_entries(rows)), _markup(
        [staff_button(fa.BTN_CASE_BACK, StaffAct.CASE, request_id, "e")]
    )


def offline_caption(now: datetime, count: int, *, daily: bool) -> str:
    text = fa.OFFLINE_COPY_CAPTION.format(date=jalali_datetime(now), n=fa_digits(count))
    return text + fa.OFFLINE_COPY_AUTO_NOTE if daily else text


def backup_panel(view: BackupPanel) -> Rendered:
    """ک۵۱: the OWNER's view of backups."""
    good = view.last_ok
    if not view.configured:
        last = fa.BACKUP_UNCONFIGURED
    elif good is None:
        last = fa.BACKUP_NEVER
    else:
        last = backup_text.last_good(
            good.finished_at, good.size_bytes or 0, good.records or 0, good.files or 0
        )
    failed = view.failed
    restore = view.restore
    if restore is None or restore.restore_checked_at is None:
        restored = fa.RESTORE_NEVER
    else:
        restored = (fa.RESTORE_OK if restore.restore_ok else fa.RESTORE_FAILED).format(
            date=jalali_datetime(restore.restore_checked_at),
            backup=jalali_datetime(restore.finished_at or restore.started_at),
        )
    text = fa.BACKUP_PANEL.format(
        last=last,
        failed=fa.BACKUP_FAILED_NONE
        if failed is None
        else fa.BACKUP_FAILED_AT.format(
            date=jalali_datetime(failed.finished_at or failed.started_at),
            reason=backup_text.reason(failed.reason),
        ),
        restore=restored,
        keep=days(view.keep_days),
    )
    return text, _markup(_home_row())
