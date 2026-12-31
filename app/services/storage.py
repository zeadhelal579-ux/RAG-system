"""Store invoice originals atomically beneath a private, tenant-specific directory."""

import os
from pathlib import Path
from typing import Protocol
from uuid import UUID

EXTENSIONS = {"image/jpeg": ".jpg", "image/png": ".png", "application/pdf": ".pdf"}


class FileStorage(Protocol):
    def save(self, tenant_id: UUID, document_id: UUID, mime: str, data: bytes) -> str: ...
    def read(self, key: str) -> bytes: ...
    def delete(self, key: str) -> None: ...


class LocalFileStorage:
    def __init__(self, root: Path):
        self.root = root.resolve()

    def ensure_ready(self) -> None:
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)

    def save(self, tenant_id: UUID, document_id: UUID, mime: str, data: bytes) -> str:
        key = f"{tenant_id}/{document_id}{EXTENSIONS[mime]}"
        destination = self._path(key)
        destination.parent.mkdir(mode=0o700, exist_ok=True)
        partial = destination.with_suffix(".part")
        try:
            with partial.open("xb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(partial, destination)
        finally:
            partial.unlink(missing_ok=True)
        return key

    def read(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)

    def _path(self, key: str) -> Path:
        path = (self.root / key).resolve()
        checked_path, checked_root = _comparison_path(path), _comparison_path(self.root)
        if not checked_path.is_relative_to(checked_root) or checked_path == checked_root:
            raise ValueError("Invalid storage key")
        return path


def _comparison_path(path: Path) -> Path:
    # Windows can resolve a long child path with an extended prefix even when its root has none.
    drive = path.drive.upper()
    if drive.startswith("\\\\?\\UNC\\"):
        return Path("\\\\" + str(path)[8:])
    if drive.startswith("\\\\?\\") and drive.endswith(":"):
        return Path(str(path)[4:])
    return path
