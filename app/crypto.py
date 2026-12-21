"""Encryption of personal data at rest: AES-256-GCM.

Blob layout: format version (1 byte) | key id (1 byte) | nonce (12 bytes) | ciphertext + tag.
The key id lets a future key rotation read old rows. The caller passes a context string (for
example "attachments.file:<storage_key>") that is authenticated with the data, so a blob copied
into another row or file does not decrypt there.

The key comes from the environment (DATA_ENCRYPTION_KEY) and is never stored beside the data.
"""

import base64
import binascii
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

FORMAT_VERSION = 1
NONCE_BYTES = 12
KEY_BYTES = 32
HEADER_BYTES = 2


class DecryptionError(Exception):
    """The blob is damaged, was made with another key, or belongs to another context."""


def decode_key(text: str) -> bytes:
    """Keys are written as URL-safe base64 of 32 random bytes."""
    try:
        key = base64.urlsafe_b64decode(text.strip().encode("ascii"))
    except binascii.Error, ValueError, UnicodeEncodeError:
        raise ValueError("not base64") from None
    if len(key) != KEY_BYTES:
        raise ValueError("must decode to 32 bytes")
    return key


def generate_key() -> str:
    return base64.urlsafe_b64encode(os.urandom(KEY_BYTES)).decode("ascii")


class Cipher:
    def __init__(self, key: bytes, key_id: int) -> None:
        if len(key) != KEY_BYTES:
            raise ValueError("key must be 32 bytes")
        if not 1 <= key_id <= 255:
            raise ValueError("key id must be 1-255")
        self._keys = {key_id: AESGCM(key)}
        self._current = key_id

    def encrypt(self, plaintext: bytes, context: str) -> bytes:
        header = bytes([FORMAT_VERSION, self._current])
        nonce = os.urandom(NONCE_BYTES)
        sealed = self._keys[self._current].encrypt(nonce, plaintext, header + context.encode())
        return header + nonce + sealed

    def decrypt(self, blob: bytes, context: str) -> bytes:
        if len(blob) < HEADER_BYTES + NONCE_BYTES + 16 or blob[0] != FORMAT_VERSION:
            raise DecryptionError("unknown format")
        aead = self._keys.get(blob[1])
        if aead is None:
            raise DecryptionError("unknown key id")
        header, nonce = blob[:HEADER_BYTES], blob[HEADER_BYTES : HEADER_BYTES + NONCE_BYTES]
        try:
            return aead.decrypt(
                nonce, blob[HEADER_BYTES + NONCE_BYTES :], header + context.encode()
            )
        except InvalidTag:
            raise DecryptionError("authentication failed") from None

    def encrypt_text(self, text: str, context: str) -> bytes:
        return self.encrypt(text.encode("utf-8"), context)

    def decrypt_text(self, blob: bytes, context: str) -> str:
        return self.decrypt(blob, context).decode("utf-8")

    def erasable_text(self, blob: bytes | None, context: str) -> str:
        """Text of a column that is NULL once its content was erased (slice 5): "" then.
        Callers that show erased records check erased_at first; this only keeps a race
        with the clean-up from failing."""
        return "" if blob is None else self.decrypt_text(blob, context)
