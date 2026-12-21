"""Encryption of backup files to a public key (docs/runbooks/backup-restore.md).

The server holds only the public key, so neither a stolen backup nor a stolen copy of the
server's settings opens a backup. The private key stays with the OWNER, off the server.

File layout (integers big-endian):

    MAGIC (8) | version (1) | recipient fingerprint (8) | ephemeral X25519 public key (32)
    then chunks: ciphertext length (4) | AES-256-GCM ciphertext of at most CHUNK bytes

The AES key is HKDF-SHA256 of the X25519 shared secret, salted with both public keys. Chunk n
uses nonce n and authenticates the header plus a final-chunk flag, so chunks cannot be
reordered, dropped, or cut off, and nothing may follow the final chunk.
"""

import base64
import binascii
import hashlib
from typing import Protocol

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
)

MAGIC = b"VKBACKUP"
VERSION = 1
CHUNK = 1 << 20
TAG = 16
HEADER_BYTES = len(MAGIC) + 1 + 8 + 32
PUBLIC_PREFIX = "vkb-public-"
SECRET_PREFIX = "vkb-secret-"  # noqa: S105  # a prefix, not a secret
_INFO = b"vakil backup v1"


class Sink(Protocol):
    def write(self, data: bytes, /) -> int: ...


class Source(Protocol):
    def read(self, size: int = -1, /) -> bytes: ...


class BackupKeyError(ValueError):
    """A key is malformed, or is not the one the backup was made for."""


class BackupDamagedError(ValueError):
    """The file is not a backup, was changed, or is incomplete."""


def _raw_public(key: X25519PublicKey) -> bytes:
    return key.public_bytes(Encoding.Raw, PublicFormat.Raw)


def _decode(text: str, prefix: str) -> bytes:
    if not text.startswith(prefix):
        raise BackupKeyError(f"a backup key starts with {prefix}")
    try:
        raw = base64.urlsafe_b64decode(text.removeprefix(prefix).encode("ascii"))
    except binascii.Error, UnicodeEncodeError:
        raise BackupKeyError("the backup key is not valid base64") from None
    if len(raw) != 32:
        raise BackupKeyError("a backup key is 32 bytes")
    return raw


def generate_keypair() -> tuple[str, str]:
    """(private, public) as text for the settings file and for the OWNER's safe."""
    private = X25519PrivateKey.generate()
    raw = private.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption())
    secret = SECRET_PREFIX + base64.urlsafe_b64encode(raw).decode("ascii")
    return secret, public_text(private)


def public_text(private: X25519PrivateKey) -> str:
    raw = _raw_public(private.public_key())
    return PUBLIC_PREFIX + base64.urlsafe_b64encode(raw).decode("ascii")


def load_public_key(text: str) -> X25519PublicKey:
    return X25519PublicKey.from_public_bytes(_decode(text.strip(), PUBLIC_PREFIX))


def load_private_key(text: str) -> X25519PrivateKey:
    return X25519PrivateKey.from_private_bytes(_decode(text.strip(), SECRET_PREFIX))


def fingerprint(public: X25519PublicKey) -> bytes:
    return hashlib.sha256(b"vkb-fingerprint" + _raw_public(public)).digest()[:8]


def _aead(shared: bytes, ephemeral: bytes, recipient: bytes) -> AESGCM:
    key = HKDF(algorithm=hashes.SHA256(), length=32, salt=ephemeral + recipient, info=_INFO)
    return AESGCM(key.derive(shared))


def _nonce(n: int) -> bytes:
    return n.to_bytes(12, "big")


class EncryptingWriter:
    """A write-only stream (enough for tarfile's "w|" mode). close() writes the final chunk;
    it does not close `out`."""

    def __init__(self, out: Sink, recipient: X25519PublicKey) -> None:
        ephemeral = X25519PrivateKey.generate()
        ephemeral_raw = _raw_public(ephemeral.public_key())
        self._header = MAGIC + bytes([VERSION]) + fingerprint(recipient) + ephemeral_raw
        self._aead = _aead(ephemeral.exchange(recipient), ephemeral_raw, _raw_public(recipient))
        self._out = out
        self._buffer = bytearray()
        self._count = 0
        self._closed = False
        out.write(self._header)

    def write(self, data: bytes) -> int:
        if self._closed:
            raise ValueError("write to a closed backup")
        self._buffer += data
        # Keep a remainder so the last chunk written is the one marked final.
        while len(self._buffer) > CHUNK:
            self._emit(bytes(self._buffer[:CHUNK]), final=False)
            del self._buffer[:CHUNK]
        return len(data)

    def _emit(self, plain: bytes, *, final: bool) -> None:
        aad = self._header + (b"\x01" if final else b"\x00")
        sealed = self._aead.encrypt(_nonce(self._count), plain, aad)
        self._count += 1
        self._out.write(len(sealed).to_bytes(4, "big") + sealed)

    def close(self) -> None:
        if not self._closed:
            self._emit(bytes(self._buffer), final=True)
            self._buffer.clear()
            self._closed = True


def _read_exact(src: Source, size: int) -> bytes:
    data = bytearray()
    while len(data) < size:
        part = src.read(size - len(data))
        if not part:
            raise BackupDamagedError("the backup is cut short")
        data += part
    return bytes(data)


class DecryptingReader:
    """A read-only stream over a backup (enough for tarfile's "r|" mode). Every byte it
    returns has been authenticated; damage raises BackupDamagedError."""

    def __init__(self, src: Source, private: X25519PrivateKey) -> None:
        try:
            header = _read_exact(src, HEADER_BYTES)
        except BackupDamagedError:
            raise BackupDamagedError("this is not a backup file") from None
        if header[: len(MAGIC)] != MAGIC or header[len(MAGIC)] != VERSION:
            raise BackupDamagedError("this is not a backup file")
        mine = private.public_key()
        if header[len(MAGIC) + 1 : len(MAGIC) + 9] != fingerprint(mine):
            raise BackupKeyError("this private key does not open the backup")
        ephemeral_raw = header[len(MAGIC) + 9 :]
        try:
            shared = private.exchange(X25519PublicKey.from_public_bytes(ephemeral_raw))
        except ValueError:
            raise BackupDamagedError("the backup header is damaged") from None
        self._aead = _aead(shared, ephemeral_raw, _raw_public(mine))
        self._header = header
        self._src = src
        self._buffer = bytearray()
        self._count = 0
        self._done = False

    def _next_chunk(self) -> None:
        size = int.from_bytes(_read_exact(self._src, 4), "big")
        if not TAG <= size <= CHUNK + TAG:
            raise BackupDamagedError("the backup is damaged")
        sealed = _read_exact(self._src, size)
        nonce = _nonce(self._count)
        self._count += 1
        for flag in (b"\x00", b"\x01"):
            try:
                plain = self._aead.decrypt(nonce, sealed, self._header + flag)
            except InvalidTag:
                continue
            self._buffer += plain
            if flag == b"\x01":
                self._done = True
                if self._src.read(1):
                    raise BackupDamagedError("the backup has data after its end")
            return
        raise BackupDamagedError("the backup was changed or is damaged")

    def read(self, size: int = -1) -> bytes:
        while not self._done and (size < 0 or len(self._buffer) < size):
            self._next_chunk()
        if size < 0:
            size = len(self._buffer)
        out = bytes(self._buffer[:size])
        del self._buffer[:size]
        return out

    @property
    def finished(self) -> bool:
        """The final chunk was read and authenticated."""
        return self._done
