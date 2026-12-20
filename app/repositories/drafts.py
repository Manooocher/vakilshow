"""Form drafts and the documents attached to them.

Every lookup that starts from an id a person can send (in a button) also filters on that
person's user id, so a guessed id finds nothing.
"""

from collections.abc import Sequence

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Attachment, FormDraft


async def create_if_missing(
    session: AsyncSession, user_id: int, service_id: int, answers_enc: bytes
) -> None:
    stmt = (
        insert(FormDraft)
        .values(user_id=user_id, service_id=service_id, answers_enc=answers_enc)
        .on_conflict_do_nothing(index_elements=["user_id", "service_id"])
    )
    await session.execute(stmt)


async def for_service(session: AsyncSession, user_id: int, service_id: int) -> FormDraft | None:
    stmt = select(FormDraft).where(FormDraft.user_id == user_id, FormDraft.service_id == service_id)
    return (await session.scalars(stmt.execution_options(populate_existing=True))).first()


async def latest(session: AsyncSession, user_id: int) -> FormDraft | None:
    stmt = (
        select(FormDraft)
        .where(FormDraft.user_id == user_id)
        .order_by(FormDraft.updated_at.desc(), FormDraft.id.desc())
        .limit(1)
    )
    return (await session.scalars(stmt.execution_options(populate_existing=True))).first()


async def focused(session: AsyncSession, user_id: int) -> FormDraft | None:
    stmt = select(FormDraft).where(FormDraft.user_id == user_id, FormDraft.is_focused.is_(True))
    stmt = stmt.order_by(FormDraft.updated_at.desc()).limit(1)
    return (await session.scalars(stmt.execution_options(populate_existing=True))).first()


async def get_owned(
    session: AsyncSession, user_id: int, draft_id: int, *, lock: bool = False
) -> FormDraft | None:
    stmt = select(FormDraft).where(FormDraft.id == draft_id, FormDraft.user_id == user_id)
    if lock:
        stmt = stmt.with_for_update()
    return (await session.scalars(stmt.execution_options(populate_existing=True))).first()


async def save(
    session: AsyncSession,
    draft_id: int,
    *,
    step: int | None = None,
    answers_enc: bytes | None = None,
    focused: bool | None = None,
) -> None:
    values: dict[str, object] = {"updated_at": func.now()}
    if step is not None:
        values["step"] = step
    if answers_enc is not None:
        values["answers_enc"] = answers_enc
    if focused is not None:
        values["is_focused"] = focused
    await session.execute(update(FormDraft).where(FormDraft.id == draft_id).values(values))


async def unfocus_all(session: AsyncSession, user_id: int) -> bool:
    """Called on every button outside the form and every command. Touches no row (and takes
    no lock) when nothing is focused, which is the common case. True if a row changed."""
    stmt = (
        update(FormDraft)
        .where(FormDraft.user_id == user_id, FormDraft.is_focused.is_(True))
        .values(is_focused=False)
        .returning(FormDraft.id)
    )
    return (await session.scalars(stmt)).first() is not None


async def delete_draft(session: AsyncSession, draft_id: int) -> None:
    await session.execute(delete(FormDraft).where(FormDraft.id == draft_id))


async def attachments(session: AsyncSession, draft_id: int) -> Sequence[Attachment]:
    stmt = select(Attachment).where(Attachment.draft_id == draft_id).order_by(Attachment.id)
    return (await session.scalars(stmt)).all()


async def count_attachments(session: AsyncSession, draft_id: int) -> int:
    stmt = select(func.count()).where(Attachment.draft_id == draft_id)
    return int((await session.scalar(stmt)) or 0)


async def has_attachment(session: AsyncSession, draft_id: int, file_unique_id: str) -> bool:
    stmt = select(Attachment.id).where(
        Attachment.draft_id == draft_id, Attachment.telegram_file_unique_id == file_unique_id
    )
    return (await session.scalars(stmt)).first() is not None


async def add_attachment(session: AsyncSession, attachment: Attachment) -> int | None:
    """Insert unless the same Telegram file is already on this draft. Returns the new id."""
    stmt = (
        insert(Attachment)
        .values(
            draft_id=attachment.draft_id,
            owner_user_id=attachment.owner_user_id,
            uploaded_by=attachment.uploaded_by,
            storage_key=attachment.storage_key,
            original_name_enc=attachment.original_name_enc,
            mime_type=attachment.mime_type,
            size_bytes=attachment.size_bytes,
            sha256_ciphertext=attachment.sha256_ciphertext,
            telegram_file_unique_id=attachment.telegram_file_unique_id,
        )
        .on_conflict_do_nothing(index_elements=["draft_id", "telegram_file_unique_id"])
        .returning(Attachment.id)
    )
    return (await session.scalars(stmt)).first()


async def delete_owned_attachment(
    session: AsyncSession, user_id: int, draft_id: int, attachment_id: int
) -> str | None:
    """Delete one document of the person's own draft. Returns its storage key."""
    stmt = (
        delete(Attachment)
        .where(
            Attachment.id == attachment_id,
            Attachment.draft_id == draft_id,
            Attachment.owner_user_id == user_id,
        )
        .returning(Attachment.storage_key)
    )
    return (await session.scalars(stmt)).first()


async def delete_attachments(session: AsyncSession, draft_id: int) -> list[str]:
    stmt = (
        delete(Attachment).where(Attachment.draft_id == draft_id).returning(Attachment.storage_key)
    )
    return list((await session.scalars(stmt)).all())


async def move_attachments_to_request(session: AsyncSession, draft_id: int, request_id: int) -> int:
    result = await session.execute(
        update(Attachment)
        .where(Attachment.draft_id == draft_id)
        .values(draft_id=None, request_id=request_id)
        .returning(Attachment.id)
    )
    return len(result.all())
