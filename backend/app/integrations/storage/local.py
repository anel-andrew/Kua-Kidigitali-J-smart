from __future__ import annotations

import hashlib
import hmac
import re
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Annotated, Protocol

from fastapi import Depends, UploadFile

from app.core.config import Settings, get_settings

# Keys are generated server-side as "<purpose>/<uuid>"; anything else is rejected, which also
# rules out path traversal.
_KEY_PATTERN = re.compile(r"^[a-z_]+/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
_CHUNK_SIZE = 1024 * 1024
SNIFF_BYTES = 64


class ObjectTooLargeError(Exception):
    """The upload exceeded its size limit; nothing was kept in storage."""


class ObjectStorage(Protocol):
    """Private object storage used by the files module (BE-04)."""

    async def save_upload(
        self, key: str, upload: UploadFile, *, max_bytes: int
    ) -> tuple[int, bytes]:
        """Stream the upload to `key`; return (size_bytes, first SNIFF_BYTES bytes)."""
        ...

    async def delete(self, key: str) -> None: ...

    def local_path(self, key: str) -> Path: ...

    async def materialize(self, key: str) -> Path | None:
        """A readable local file holding the object's bytes, or None if the object is gone."""
        ...

    def signed_url(self, *, file_id: uuid.UUID, expires_at: datetime) -> str: ...

    def verify_signature(self, *, file_id: uuid.UUID, expires: int, signature: str) -> bool: ...


class LocalDiskStorage:
    """Private on-disk object storage for development and tests.

    Objects are never served statically. Downloads go through the API's signed, short-lived
    `/files/{id}/content` link, the local stand-in for an object store's presigned URL.
    """

    def __init__(self, *, root: Path, secret_key: str, base_url: str, api_prefix: str) -> None:
        self.root = root
        self._signing_key = hmac.new(
            secret_key.encode("utf-8"), b"kk-storage-url-v1", hashlib.sha256
        ).digest()
        self._base_url = base_url.rstrip("/")
        self._api_prefix = api_prefix

    def local_path(self, key: str) -> Path:
        if not _KEY_PATTERN.fullmatch(key):
            raise ValueError("Invalid object key.")
        return self.root / key

    async def save_upload(
        self, key: str, upload: UploadFile, *, max_bytes: int
    ) -> tuple[int, bytes]:
        path = self.local_path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        size = 0
        head = b""
        try:
            with path.open("wb") as handle:
                while chunk := await upload.read(_CHUNK_SIZE):
                    size += len(chunk)
                    if size > max_bytes:
                        raise ObjectTooLargeError
                    if len(head) < SNIFF_BYTES:
                        head += chunk[: SNIFF_BYTES - len(head)]
                    handle.write(chunk)
        except BaseException:
            path.unlink(missing_ok=True)
            raise
        return size, head

    async def delete(self, key: str) -> None:
        self.local_path(key).unlink(missing_ok=True)

    async def materialize(self, key: str) -> Path | None:
        path = self.local_path(key)
        return path if path.is_file() else None

    def _sign(self, file_id: uuid.UUID, expires: int) -> str:
        message = f"{file_id}:{expires}".encode()
        return hmac.new(self._signing_key, message, hashlib.sha256).hexdigest()

    def signed_url(self, *, file_id: uuid.UUID, expires_at: datetime) -> str:
        expires = int(expires_at.timestamp())
        signature = self._sign(file_id, expires)
        return (
            f"{self._base_url}{self._api_prefix}/files/{file_id}/content"
            f"?expires={expires}&signature={signature}"
        )

    def verify_signature(self, *, file_id: uuid.UUID, expires: int, signature: str) -> bool:
        if expires < int(time.time()):
            return False
        return hmac.compare_digest(self._sign(file_id, expires), signature)


def get_storage(settings: Annotated[Settings, Depends(get_settings)]) -> ObjectStorage:
    if settings.storage_backend == "vercel_blob":
        # Imported here so local development and tests do not need the Vercel SDK installed.
        from app.integrations.storage.vercel_blob import VercelBlobStorage

        return VercelBlobStorage(
            cache_root=Path(settings.blob_cache_dir),
            access=settings.blob_access,
            secret_key=settings.secret_key,
            base_url=settings.public_api_base_url,
            api_prefix=settings.api_v1_prefix,
        )
    if settings.storage_backend == "s3":
        from app.integrations.storage.s3 import S3Storage

        return S3Storage(
            cache_root=Path(settings.blob_cache_dir),
            bucket=settings.storage_bucket,
            endpoint_url=settings.storage_s3_endpoint_url,
            region=settings.storage_s3_region,
            access_key_id=settings.storage_s3_access_key_id,
            secret_access_key=settings.storage_s3_secret_access_key,
            secret_key=settings.secret_key,
            base_url=settings.public_api_base_url,
            api_prefix=settings.api_v1_prefix,
        )
    return LocalDiskStorage(
        root=Path(settings.local_storage_dir),
        secret_key=settings.secret_key,
        base_url=settings.public_api_base_url,
        api_prefix=settings.api_v1_prefix,
    )


StorageDep = Annotated[ObjectStorage, Depends(get_storage)]
