"""The backup file format: encrypted to a public key, opened only by its private key, and any
change, cut or addition is refused (AC-20)."""

import io
import os

import pytest

from app.backup import crypto
from app.backup.crypto import (
    BackupDamagedError,
    BackupKeyError,
    DecryptingReader,
    EncryptingWriter,
    generate_keypair,
    load_private_key,
    load_public_key,
)


def seal(data: bytes, public: str, *, pieces: int = 7) -> bytes:
    out = io.BytesIO()
    writer = EncryptingWriter(out, load_public_key(public))
    step = max(1, len(data) // pieces)
    for start in range(0, len(data), step):
        writer.write(data[start : start + step])
    writer.close()
    return out.getvalue()


def unseal(blob: bytes, secret: str) -> bytes:
    reader = DecryptingReader(io.BytesIO(blob), load_private_key(secret))
    data = reader.read()
    if not reader.finished:
        raise AssertionError("the reader did not reach the final chunk")
    return data


@pytest.mark.parametrize("size", [0, 1, crypto.CHUNK - 1, crypto.CHUNK, 3 * crypto.CHUNK + 17])
def test_round_trip(size: int) -> None:
    secret, public = generate_keypair()
    data = os.urandom(size)
    blob = seal(data, public)
    if size >= 64:  # a short message may share a byte with the ciphertext by chance
        assert data[:64] not in blob
    assert unseal(blob, secret) == data


def test_small_reads_return_everything() -> None:
    secret, public = generate_keypair()
    data = os.urandom(2 * crypto.CHUNK + 5)
    reader = DecryptingReader(io.BytesIO(seal(data, public)), load_private_key(secret))
    parts = []
    while part := reader.read(4096):
        parts.append(part)
    assert b"".join(parts) == data
    assert reader.finished


def test_wrong_private_key_is_refused() -> None:
    _, public = generate_keypair()
    other_secret, _ = generate_keypair()
    with pytest.raises(BackupKeyError):
        unseal(seal(b"records", public), other_secret)


@pytest.mark.parametrize("where", [crypto.HEADER_BYTES - 1, crypto.HEADER_BYTES + 3, -1])
def test_a_changed_byte_is_refused(where: int) -> None:
    secret, public = generate_keypair()
    blob = bytearray(seal(os.urandom(crypto.CHUNK + 100), public))
    blob[where] ^= 0x01
    with pytest.raises((BackupDamagedError, BackupKeyError)):
        unseal(bytes(blob), secret)


def test_a_file_cut_at_a_chunk_boundary_is_refused() -> None:
    """Dropping the final chunk must not look like a shorter, complete backup."""
    secret, public = generate_keypair()
    blob = seal(os.urandom(2 * crypto.CHUNK), public, pieces=2)
    first_chunk_end = crypto.HEADER_BYTES + crypto.CHUNK + crypto.TAG
    with pytest.raises(BackupDamagedError):
        unseal(blob[:first_chunk_end], secret)


def test_a_cut_file_is_refused() -> None:
    secret, public = generate_keypair()
    blob = seal(os.urandom(5000), public)
    with pytest.raises(BackupDamagedError):
        unseal(blob[:-1], secret)


def test_data_after_the_end_is_refused() -> None:
    secret, public = generate_keypair()
    blob = seal(b"records", public)
    with pytest.raises(BackupDamagedError):
        unseal(blob + b"more", secret)


def test_not_a_backup_is_refused() -> None:
    secret, _ = generate_keypair()
    with pytest.raises(BackupDamagedError):
        unseal(b"PGDMP" + os.urandom(100), secret)


@pytest.mark.parametrize(
    "text",
    ["", "vkb-public-", "vkb-public-AAAA", "vkb-secret-" + "A" * 43 + "=", "ssh-ed25519 AAAA"],
)
def test_bad_public_key_text_is_refused(text: str) -> None:
    with pytest.raises(BackupKeyError):
        load_public_key(text)


def test_keys_are_told_apart() -> None:
    secret, public = generate_keypair()
    with pytest.raises(BackupKeyError):
        load_public_key(secret)
    with pytest.raises(BackupKeyError):
        load_private_key(public)
