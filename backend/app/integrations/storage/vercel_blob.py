"""Vercel Blob object storage adapter (MEMORY D13).

Objects live in a Vercel Blob store, so they survive between function invocations. Nothing else
about the files API changes: blobs are never linked to directly, and downloads still go through
the API's signed, short-lived `/files/{id}/content` link, which reads the bytes back from the
store. Credentials come from the environment (`BLOB_READ_WRITE_TOKEN`, set by Vercel when the
store is connected to the project).
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime
from pathlib import Path
from typing import Literal

from fastapi import UploadFile
from vercel import blob

from app.integrations.storage.local import LocalDiskStorage


class VercelBlobStorage:
    """`ObjectStorage` backed by a Vercel Blob store.

    A small on-disk cache (under /tmp on Vercel) holds each object while it is being uploaded,
    scanned or served. The cache may vanish at any time; the Blob store is the source of truth.
    """

    def __init__(
        self,
        *,
        cache_root: Path,
        access: Literal["private", "public"],
        secret_key: str,
        base_url: str,
        api_prefix: str,
    ) -> None:
        self._access = access
        # Reuses the local adapter for key validation, size-limited streaming and link signing.
        self._cache = LocalDiskStorage(
            root=cache_root, secret_key=secret_key, base_url=base_url, api_prefix=api_prefix
        )

    def local_path(self, key: str) -> Path:
        return self._cache.local_path(key)

    async def save_upload(
        self, key: str, upload: UploadFile, *, max_bytes: int
    ) -> tuple[int, bytes]:
        # Spool to the cache first so the size limit is enforced before anything is stored.
        size, head = await self._cache.save_upload(key, upload, max_bytes=max_bytes)
        path = self._cache.local_path(key)
        try:
            # Keys are unique UUIDs, so a retry after a half-finished upload may overwrite.
            await blob.put_blob(
                key,
                path.read_bytes(),
                access=self._access,
                content_type="application/octet-stream",
                allow_overwrite=True,
            )
        except BaseException:
            path.unlink(missing_ok=True)
            raise
        return size, head

    async def delete(self, key: str) -> None:
        await self._cache.delete(key)
        await blob.delete_blob(key)  # deleting a missing blob succeeds

    async def materialize(self, key: str) -> Path | None:
        path = self._cache.local_path(key)
        if path.is_file():
            return path
        path.parent.mkdir(parents=True, exist_ok=True)
        # Write to a private temporary name, then rename, so a concurrent request never
        # serves a half-downloaded file.
        partial = path.with_name(f"{path.name}.{uuid.uuid4().hex}.part")
        try:
            async with blob.stream_blob(key, access=self._access) as download:
                with partial.open("wb") as handle:
                    async for chunk in download:
                        handle.write(chunk)
            os.replace(partial, path)
        except blob.BlobNotFoundError:
            return None
        finally:
            partial.unlink(missing_ok=True)
        return path

    def signed_url(self, *, file_id: uuid.UUID, expires_at: datetime) -> str:
        return self._cache.signed_url(file_id=file_id, expires_at=expires_at)

    def verify_signature(self, *, file_id: uuid.UUID, expires: int, signature: str) -> bool:
        return self._cache.verify_signature(file_id=file_id, expires=expires, signature=signature)
