"""Text that a person types outside the request form: a staff question, the parts of a
quote, a tracking code to search, a customer's answer, a phone number, and from slice 4 the
agreement date, payment reference, result note, and support messages.

One input per person, kept in PostgreSQL so a restart loses nothing. Like the form, an
input takes text only while it is focused: any other button or command clears the flag.
Typed text is encrypted at rest.
"""

import json
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.crypto import Cipher
from app.models import PendingInput
from app.repositories import inputs as repo

QUESTION = "question"
QUOTE = "quote"
SEARCH = "search"
ANSWER = "answer"
PHONE = "phone"
AGREEMENT = "agreement"
PAYMENT = "payment"
DELIVERY = "delivery"
TICKET = "ticket"
TICKET_REPLY = "ticket_reply"
TICKET_ANSWER = "ticket_answer"

type Data = dict[str, str]


@dataclass(frozen=True)
class InputState:
    id: int
    user_id: int
    kind: str
    target_id: int | None
    step: int
    data: Data
    is_focused: bool


def data_context(user_id: int) -> str:
    return f"pending_inputs.data:{user_id}"


class Inputs:
    def __init__(self, cipher: Cipher) -> None:
        self._cipher = cipher

    def _encrypt(self, user_id: int, data: Data) -> bytes:
        plain = json.dumps(data, ensure_ascii=False).encode("utf-8")
        return self._cipher.encrypt(plain, data_context(user_id))

    def _state(self, row: PendingInput) -> InputState:
        loaded = json.loads(self._cipher.decrypt(row.data_enc, data_context(row.user_id)))
        if not isinstance(loaded, dict):
            raise TypeError("input data is not an object")
        return InputState(
            id=row.id,
            user_id=row.user_id,
            kind=row.kind,
            target_id=row.target_id,
            step=row.step,
            data={str(k): str(v) for k, v in loaded.items()},
            is_focused=row.is_focused,
        )

    async def start(
        self, session: AsyncSession, user_id: int, kind: str, target_id: int | None
    ) -> InputState:
        """Open an input, in the caller's transaction. The same kind and target as the
        current one keeps what was typed (an answer survives leaving and coming back);
        anything else replaces it, with a new id."""
        current = await repo.of_user(session, user_id, lock=True)
        if current is not None and current.kind == kind and current.target_id == target_id:
            await repo.save(session, current.id, focused=True)
            current.is_focused = True
            return self._state(current)
        row = await repo.replace(session, user_id, kind, target_id, self._encrypt(user_id, {}))
        return self._state(row)

    async def focused(self, session: AsyncSession, user_id: int) -> InputState | None:
        row = await repo.of_user(session, user_id)
        return None if row is None or not row.is_focused else self._state(row)

    async def current(
        self, session: AsyncSession, user_id: int, *, lock: bool = False
    ) -> InputState | None:
        row = await repo.of_user(session, user_id, lock=lock)
        return None if row is None else self._state(row)

    async def owned(
        self, session: AsyncSession, user_id: int, input_id: int, *, lock: bool = True
    ) -> InputState | None:
        """The caller's input with this id; None for anyone else's id."""
        row = await repo.get_owned(session, user_id, input_id, lock=lock)
        return None if row is None else self._state(row)

    async def save(
        self,
        session: AsyncSession,
        state: InputState,
        *,
        step: int | None = None,
        data: Data | None = None,
        focused: bool | None = None,
    ) -> InputState:
        await repo.save(
            session,
            state.id,
            step=step,
            data_enc=None if data is None else self._encrypt(state.user_id, data),
            focused=focused,
        )
        return InputState(
            id=state.id,
            user_id=state.user_id,
            kind=state.kind,
            target_id=state.target_id,
            step=state.step if step is None else step,
            data=state.data if data is None else data,
            is_focused=state.is_focused if focused is None else focused,
        )

    async def remove(self, session: AsyncSession, state: InputState) -> None:
        await repo.remove(session, state.id)

    async def unfocus(self, session: AsyncSession, user_id: int) -> bool:
        changed = await repo.unfocus(session, user_id)
        await session.commit()
        return changed
