"""Typed input in progress outside the request form (questions, quotes, answers, search).

Every lookup filters on the user id: an input id in a button finds nothing for anyone else.
"""

from sqlalchemy import delete, func, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import PendingInput


async def replace(
    session: AsyncSession, user_id: int, kind: str, target_id: int | None, data_enc: bytes
) -> PendingInput:
    """Start a new input for the user, replacing any other. Focused."""
    stmt = (
        insert(PendingInput)
        .values(
            user_id=user_id,
            kind=kind,
            target_id=target_id,
            step=1,
            data_enc=data_enc,
            is_focused=True,
        )
        .on_conflict_do_update(
            index_elements=["user_id"],
            set_={
                # A new id, so buttons of the replaced input no longer match.
                "id": text("nextval('pending_inputs_id_seq')"),
                "kind": kind,
                "target_id": target_id,
                "step": 1,
                "data_enc": data_enc,
                "is_focused": True,
                "updated_at": func.now(),
            },
        )
        .returning(PendingInput)
    )
    return (await session.scalars(stmt.execution_options(populate_existing=True))).one()


async def of_user(
    session: AsyncSession, user_id: int, *, lock: bool = False
) -> PendingInput | None:
    stmt = select(PendingInput).where(PendingInput.user_id == user_id)
    if lock:
        stmt = stmt.with_for_update()
    return (await session.scalars(stmt.execution_options(populate_existing=True))).first()


async def get_owned(
    session: AsyncSession, user_id: int, input_id: int, *, lock: bool = False
) -> PendingInput | None:
    stmt = select(PendingInput).where(PendingInput.id == input_id, PendingInput.user_id == user_id)
    if lock:
        stmt = stmt.with_for_update()
    return (await session.scalars(stmt.execution_options(populate_existing=True))).first()


async def save(
    session: AsyncSession,
    input_id: int,
    *,
    step: int | None = None,
    data_enc: bytes | None = None,
    focused: bool | None = None,
) -> None:
    values: dict[str, object] = {"updated_at": func.now()}
    if step is not None:
        values["step"] = step
    if data_enc is not None:
        values["data_enc"] = data_enc
    if focused is not None:
        values["is_focused"] = focused
    await session.execute(update(PendingInput).where(PendingInput.id == input_id).values(values))


async def remove(session: AsyncSession, input_id: int) -> None:
    await session.execute(delete(PendingInput).where(PendingInput.id == input_id))


async def unfocus(session: AsyncSession, user_id: int) -> bool:
    """Touches nothing (and takes no lock) when nothing is focused. True if a row changed."""
    stmt = (
        update(PendingInput)
        .where(PendingInput.user_id == user_id, PendingInput.is_focused.is_(True))
        .values(is_focused=False)
        .returning(PendingInput.id)
    )
    return (await session.scalars(stmt)).first() is not None
