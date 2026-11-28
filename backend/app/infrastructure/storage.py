import hashlib
import shutil
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol
from uuid import UUID, uuid4

from starlette.concurrency import run_in_threadpool

from app.core.config import Settings


class AsyncBinaryReader(Protocol):
    async def read(self, size: int = -1) -> bytes: ...


@dataclass(frozen=True)
class StoredObject:
    key: str
    size_bytes: int
    sha256: str


class StorageObjectNotFoundError(FileNotFoundError):
    pass


class MediaStoragePort(Protocol):
    async def save(
        self,
        project_id: UUID,
        media_id: UUID,
        original_filename: str,
        reader: AsyncBinaryReader,
    ) -> StoredObject: ...

    def path_for(self, key: str) -> Path: ...

    async def archive(self, key: str) -> None: ...


class LocalMediaStorage:
    """Development storage adapter with a persistent local media root.

    The business model only stores server-generated storage keys. A production
    S3 adapter can implement the same interface without exposing bucket keys.
    """

    def __init__(self, settings: Settings) -> None:
        self.root = Path(settings.media_root).resolve()
        self.max_bytes = settings.media_max_upload_bytes
        self.root.mkdir(parents=True, exist_ok=True)
        (self.root / ".tmp").mkdir(parents=True, exist_ok=True)
        (self.root / ".trash").mkdir(parents=True, exist_ok=True)

    def path_for(self, key: str) -> Path:
        if not key or key.startswith("/") or ".." in Path(key).parts:
            raise StorageObjectNotFoundError(key)
        path = (self.root / key).resolve()
        if self.root not in path.parents or not path.is_file():
            raise StorageObjectNotFoundError(key)
        return path

    async def save(
        self,
        project_id: UUID,
        media_id: UUID,
        original_filename: str,
        reader: AsyncBinaryReader,
    ) -> StoredObject:
        suffix = Path(original_filename).suffix.lower()[:16]
        key = f"project/{project_id}/{media_id}{suffix}"
        destination = self.root / key
        destination.parent.mkdir(parents=True, exist_ok=True)
        temp_path = self.root / ".tmp" / f"{uuid4().hex}.upload"
        digest = hashlib.sha256()
        size = 0

        try:
            with temp_path.open("wb") as handle:
                while chunk := await reader.read(1024 * 1024):
                    size += len(chunk)
                    if size > self.max_bytes:
                        raise ValueError("upload too large")
                    digest.update(chunk)
                    await run_in_threadpool(handle.write, chunk)
            if size == 0:
                raise ValueError("empty upload")
            await run_in_threadpool(temp_path.replace, destination)
        except Exception:
            temp_path.unlink(missing_ok=True)
            raise

        return StoredObject(key=key, size_bytes=size, sha256=digest.hexdigest())

    def file_size(self, key: str) -> int:
        return self.path_for(key).stat().st_size

    async def archive(self, key: str) -> None:
        path = self.path_for(key)
        timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        archived = self.root / ".trash" / f"{timestamp}-{uuid4().hex}-{path.name}"
        await run_in_threadpool(shutil.move, str(path), str(archived))
