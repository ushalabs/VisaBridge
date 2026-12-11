"""Private document storage. Local filesystem in development; S3 adapter stays disabled until approved."""
import os
import secrets
from pathlib import Path
from typing import Protocol

from app.core.config import get_settings


class Storage(Protocol):
    def put(self, data: bytes) -> str: ...
    def get(self, key: str) -> bytes: ...
    def delete(self, key: str) -> None: ...
    def path_for(self, key: str) -> Path: ...


class LocalStorage:
    def __init__(self, root: str | None = None):
        self.root = Path(root or get_settings().storage_dir).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        # Keys are generated server-side (hex only); reject anything else to rule out traversal.
        if not key or any(c not in "0123456789abcdef" for c in key):
            raise ValueError("invalid storage key")
        p = (self.root / key[:2] / key).resolve()
        if self.root not in p.parents:
            raise ValueError("invalid storage key")
        return p

    def put(self, data: bytes) -> str:
        key = secrets.token_hex(24)
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        return key

    def get(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def delete(self, key: str) -> None:
        p = self._path(key)
        if p.exists():
            p.unlink()

    def path_for(self, key: str) -> Path:
        return self._path(key)


def get_storage() -> Storage:
    return LocalStorage()
