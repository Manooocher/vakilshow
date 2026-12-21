"""File storage on a private volume. Paths come only from random keys, never from names."""

import os
import re
import secrets
from pathlib import Path

_KEY = re.compile(r"[a-f0-9]{32}")


class FileStorage:
    def __init__(self, base_dir: Path) -> None:
        self._base = base_dir

    def _path(self, key: str) -> Path:
        if not _KEY.fullmatch(key):
            raise ValueError("invalid storage key")
        return self._base / key[:2] / key

    @staticmethod
    def new_key() -> str:
        return secrets.token_hex(16)

    def save(self, data: bytes) -> str:
        key = self.new_key()
        self.write(key, data)
        return key

    def write(self, key: str, data: bytes) -> None:
        """Write atomically under a key the caller chose with new_key()."""
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        tmp = path.with_suffix(".tmp")
        with open(tmp, "wb", opener=lambda p, f: os.open(p, f, 0o600)) as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        tmp.replace(path)

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)

    def entries(self) -> list[tuple[str, float]]:
        """(name, modification time) of every stored file, including leftovers of an
        interrupted write (name ending in .tmp). For the orphan sweep."""
        found: list[tuple[str, float]] = []
        if not self._base.is_dir():
            return found
        for folder in self._base.iterdir():
            if not folder.is_dir() or len(folder.name) != 2:
                continue
            for path in folder.iterdir():
                key = path.name.removesuffix(".tmp")
                if path.is_file() and _KEY.fullmatch(key) and key.startswith(folder.name):
                    found.append((path.name, path.stat().st_mtime))
        return found

    def delete_entry(self, name: str) -> None:
        """Remove a file listed by entries()."""
        key = name.removesuffix(".tmp")
        path = self._path(key)
        (path.with_suffix(".tmp") if name.endswith(".tmp") else path).unlink(missing_ok=True)

    def read(self, key: str) -> bytes | None:
        try:
            return self._path(key).read_bytes()
        except FileNotFoundError:
            return None
