"""Feed Telegram updates through the real dispatcher without network access.

RecordingSession replaces aiogram's HTTP session: every Bot API call is recorded and answered
with a valid fake result. Tests then assert on the recorded calls.
"""

import itertools
from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from typing import Any, cast

from aiogram import Bot, Dispatcher
from aiogram.client.session.base import BaseSession
from aiogram.methods import (
    AnswerCallbackQuery,
    DeleteMessage,
    EditMessageText,
    GetFile,
    GetMe,
    LeaveChat,
    SendDocument,
    SendMessage,
    SetMyCommands,
)
from aiogram.methods.base import TelegramMethod, TelegramType
from aiogram.types import (
    CallbackQuery,
    Chat,
    ChatMemberBanned,
    ChatMemberLeft,
    ChatMemberMember,
    ChatMemberUpdated,
    Contact,
    Document,
    File,
    InaccessibleMessage,
    Message,
    PhotoSize,
    Update,
    User,
)

BOT_USER_ID = 123456  # matches the token prefix used in tests


def bot_user() -> User:
    return User(id=BOT_USER_ID, is_bot=True, first_name="TestBot", username="test_bot")


def person(user_id: int) -> User:
    return User(id=user_id, is_bot=False, first_name="Person")


class RecordingSession(BaseSession):
    def __init__(self) -> None:
        super().__init__()
        self.requests: list[TelegramMethod[Any]] = []
        self.failures: dict[type[TelegramMethod[Any]], Exception] = {}
        self._ids = itertools.count(5000)
        # Files people "uploaded": file_id -> bytes served by getFile and the download URL.
        self.uploads: dict[str, bytes] = {}
        # file_id -> size getFile reports, when a test wants it to differ from the bytes.
        self.reported_sizes: dict[str, int] = {}
        self.downloads: list[str] = []

    async def close(self) -> None:
        return None

    async def make_request(
        self,
        bot: Bot,
        method: TelegramMethod[TelegramType],
        timeout: int | None = None,  # noqa: ASYNC109  # aiogram signature
    ) -> TelegramType:
        self.requests.append(method)
        failure = self.failures.pop(type(method), None)
        if failure is not None:
            raise failure
        return cast(TelegramType, self._respond(method))

    async def stream_content(
        self,
        url: str,
        headers: dict[str, Any] | None = None,
        timeout: int = 30,  # noqa: ASYNC109  # aiogram signature
        chunk_size: int = 65536,
        raise_for_status: bool = True,
    ) -> AsyncGenerator[bytes]:
        file_id = url.rsplit("/", 1)[-1]
        if file_id not in self.uploads:
            raise AssertionError("tests must not download files they did not upload")
        self.downloads.append(file_id)
        data = self.uploads[file_id]
        for start in range(0, len(data), chunk_size):
            yield data[start : start + chunk_size]

    def _message(self, chat_id: int | str, **fields: Any) -> Message:
        return Message(
            message_id=next(self._ids),
            date=datetime.now(UTC),
            chat=Chat(id=int(chat_id), type="private"),
            from_user=bot_user(),
            **fields,
        )

    def _respond(self, method: TelegramMethod[Any]) -> Any:
        match method:
            case SendMessage():
                return self._message(method.chat_id or 0, text=method.text)
            case EditMessageText():
                return self._message(method.chat_id or 0, text=method.text)
            case SendDocument():
                n = next(self._ids)
                return self._message(
                    method.chat_id or 0,
                    document=Document(file_id=f"tg-file-{n}", file_unique_id=f"u{n}"),
                    caption=method.caption,
                )
            case AnswerCallbackQuery() | SetMyCommands() | DeleteMessage() | LeaveChat():
                return True
            case GetMe():
                return bot_user()
            case GetFile():
                data = self.uploads[method.file_id]
                return File(
                    file_id=method.file_id,
                    file_unique_id=f"u-{method.file_id}",
                    file_size=self.reported_sizes.get(method.file_id, len(data)),
                    file_path=f"documents/{method.file_id}",
                )
        raise AssertionError(f"unexpected Bot API call in test: {type(method).__name__}")


class FakeTelegram:
    """A person's side of the conversation."""

    def __init__(self, dp: Dispatcher, bot: Bot, session: RecordingSession) -> None:
        self.dp = dp
        self.bot = bot
        self.session = session
        self._update_ids = itertools.count(1)
        self._message_ids = itertools.count(1)

    @property
    def requests(self) -> list[TelegramMethod[Any]]:
        return self.session.requests

    def clear(self) -> None:
        self.session.requests.clear()

    def of_type[T](self, kind: type[T]) -> list[T]:
        return [r for r in self.session.requests if isinstance(r, kind)]

    async def feed(self, **update: Any) -> None:
        await self.dp.feed_update(self.bot, Update(update_id=next(self._update_ids), **update))

    def user_message(self, user_id: int, chat_type: str = "private", **fields: Any) -> Message:
        return Message(
            message_id=next(self._message_ids),
            date=datetime.now(UTC),
            chat=Chat(id=user_id, type=chat_type),
            from_user=person(user_id),
            **fields,
        )

    async def send_text(self, user_id: int, text: str, chat_type: str = "private") -> None:
        await self.feed(message=self.user_message(user_id, chat_type, text=text))

    async def send_photo(
        self,
        user_id: int,
        data: bytes | None = None,
        unique_id: str = "pu",
        caption: str | None = None,
    ) -> None:
        """A photo. With data, the bot can download it (as a JPEG, as Telegram sends photos)."""
        file_id = f"photo-{unique_id}"
        if data is not None:
            self.session.uploads[file_id] = data
        photo = [
            PhotoSize(
                file_id=f"{file_id}-small", file_unique_id=f"{unique_id}-s", width=10, height=10
            ),
            PhotoSize(
                file_id=file_id,
                file_unique_id=unique_id,
                width=1000,
                height=1000,
                file_size=None if data is None else len(data),
            ),
        ]
        await self.feed(message=self.user_message(user_id, photo=photo, caption=caption))

    async def send_document(
        self,
        user_id: int,
        data: bytes,
        name: str | None = "contract.pdf",
        unique_id: str = "doc1",
        *,
        declared_size: int | None = None,
        caption: str | None = None,
    ) -> None:
        """A file sent as a document. declared_size is what the message claims."""
        file_id = f"file-{unique_id}"
        self.session.uploads[file_id] = data
        document = Document(
            file_id=file_id,
            file_unique_id=unique_id,
            file_name=name,
            file_size=len(data) if declared_size is None else declared_size,
        )
        await self.feed(message=self.user_message(user_id, document=document, caption=caption))

    async def send_contact(self, user_id: int, phone: str, contact_user_id: int | None) -> None:
        """A shared contact. contact_user_id is the Telegram id of the contact's owner:
        the sender's own id when they used the «share my number» button."""
        contact = Contact(phone_number=phone, first_name="Person", user_id=contact_user_id)
        await self.feed(message=self.user_message(user_id, contact=contact))

    async def press(
        self,
        user_id: int,
        data: str,
        message_id: int = 77,
        *,
        accessible: bool = True,
        protected: bool | None = True,
    ) -> None:
        """Press a button. accessible=False is a message older than 48 hours: Telegram then
        sends an InaccessibleMessage and the bot can no longer edit it. protected is whether
        the message under the button was sent with protect_content (staff screens are)."""
        chat = Chat(id=user_id, type="private")
        bot_message: Message | InaccessibleMessage = (
            Message(
                message_id=message_id,
                date=datetime.now(UTC),
                chat=chat,
                from_user=bot_user(),
                text="screen",
                has_protected_content=protected,
            )
            if accessible
            else InaccessibleMessage(chat=chat, message_id=message_id)
        )
        query = CallbackQuery(
            id=str(next(self._update_ids)),
            from_user=person(user_id),
            chat_instance="ci",
            data=data,
            message=bot_message,
        )
        await self.feed(callback_query=query)

    async def set_blocked(self, user_id: int, blocked: bool) -> None:
        member = ChatMemberMember(user=bot_user())
        banned = ChatMemberBanned(user=bot_user(), until_date=datetime.fromtimestamp(0, UTC))
        old, new = (member, banned) if blocked else (banned, member)
        event = ChatMemberUpdated(
            chat=Chat(id=user_id, type="private"),
            from_user=person(user_id),
            date=datetime.now(UTC),
            old_chat_member=old,
            new_chat_member=new,
        )
        await self.feed(my_chat_member=event)

    async def add_to_chat(
        self, user_id: int, chat_id: int, chat_type: str, *, joined: bool
    ) -> None:
        """Someone adds the bot to a group or channel (joined) or removes it."""
        member = ChatMemberMember(user=bot_user())
        left = ChatMemberLeft(user=bot_user())
        old, new = (left, member) if joined else (member, left)
        event = ChatMemberUpdated(
            chat=Chat(id=chat_id, type=chat_type),
            from_user=person(user_id),
            date=datetime.now(UTC),
            old_chat_member=old,
            new_chat_member=new,
        )
        await self.feed(my_chat_member=event)

    # Convenience accessors
    def texts(self) -> list[str]:
        sent = [m.text for m in self.of_type(SendMessage)]
        edited = [m.text for m in self.of_type(EditMessageText)]
        return [t for t in sent + edited if isinstance(t, str)]

    def last_screen(self) -> SendMessage | EditMessageText:
        screens = [r for r in self.requests if isinstance(r, SendMessage | EditMessageText)]
        assert screens, "no screen was shown"
        return screens[-1]

    def toasts(self) -> list[str | None]:
        return [a.text for a in self.of_type(AnswerCallbackQuery)]
