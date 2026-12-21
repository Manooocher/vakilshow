"""Encrypted document files: one place that checks, writes, reads and deletes them.

Used by the request form, by answers to the office's questions, and by staff viewing a case.
"""

import asyncio
import hashlib
import logging

from app.crypto import Cipher, DecryptionError
from app.logging import log_event
from app.models import Attachment
from app.services import uploads
from app.storage import FileStorage

logger = logging.getLogger(__name__)


def file_context(storage_key: str) -> str:
    return f"attachments.file:{storage_key}"


def name_context(storage_key: str) -> str:
    return f"attachments.original_name:{storage_key}"


def check(data: bytes, claimed_type: str | None) -> tuple[str, str]:
    """(content type, "") for an acceptable file, else ("", reason): too_big, bad_type or
    active_pdf (a PDF with scripts, launch actions or embedded files)."""
    if len(data) > uploads.MAX_DOCUMENT_BYTES:
        return "", "too_big"
    content_type = uploads.type_from_content(data)
    if content_type is None or (claimed_type is not None and claimed_type != content_type):
        return "", "bad_type"
    if content_type == uploads.PDF and uploads.pdf_is_active(data):
        return "", "active_pdf"
    return content_type, ""


class DocumentStore:
    def __init__(self, cipher: Cipher, storage: FileStorage) -> None:
        self._cipher = cipher
        self._storage = storage

    async def write(
        self,
        data: bytes,
        content_type: str,
        *,
        owner_user_id: int,
        original_name: str | None,
        file_unique_id: str,
    ) -> Attachment:
        """Encrypt and write the file under a random name. Returns its row, not yet added
        to any session: the caller adds it and deletes the file if the row never commits."""
        key = self._storage.new_key()
        blob = self._cipher.encrypt(data, file_context(key))
        await asyncio.to_thread(self._storage.write, key, blob)
        return Attachment(
            owner_user_id=owner_user_id,
            uploaded_by="customer",
            storage_key=key,
            original_name_enc=None
            if original_name is None
            else self._cipher.encrypt_text(original_name, name_context(key)),
            mime_type=content_type,
            size_bytes=len(data),
            sha256_ciphertext=hashlib.sha256(blob).hexdigest(),
            telegram_file_unique_id=file_unique_id,
        )

    def original_name(self, attachment: Attachment) -> str | None:
        if attachment.original_name_enc is None:
            return None
        return self._cipher.decrypt_text(
            attachment.original_name_enc, name_context(attachment.storage_key)
        )

    async def read(self, attachment: Attachment) -> bytes | None:
        """The plain file, or None if it is missing or was changed on disk."""
        try:
            blob = await asyncio.to_thread(self._storage.read, attachment.storage_key)
        except OSError:
            blob = None
        if blob is None:
            log_event(
                logger, "attachment.integrity_failed", attachment_id=attachment.id, reason="missing"
            )
            return None
        if hashlib.sha256(blob).hexdigest() != attachment.sha256_ciphertext:
            log_event(
                logger, "attachment.integrity_failed", attachment_id=attachment.id, reason="hash"
            )
            return None
        try:
            return self._cipher.decrypt(blob, file_context(attachment.storage_key))
        except DecryptionError:
            log_event(
                logger, "attachment.integrity_failed", attachment_id=attachment.id, reason="decrypt"
            )
            return None

    async def delete(self, key: str) -> None:
        """Remove an encrypted file. A failure leaves an orphan file (encrypted, without a
        row), which is logged and does not undo what was already committed."""
        try:
            await asyncio.to_thread(self._storage.delete, key)
        except OSError:
            log_event(logger, "attachment.file_delete_failed", level=logging.ERROR)
