"""S3-compatible object storage adapter, used with Neon Object Storage (MEMORY D13).

Objects live in a bucket, so they survive between function invocations. Nothing else about the
files API changes: objects are never linked to directly, and downloads still go through the
API's signed, short-lived `/files/{id}/content` link, which reads the bytes back from the bucket.
That holds whether the bucket itself is private or public-read.
"""

from __future__ import annotations

import asyncio
import os
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
from fastapi import UploadFile

from app.integrations.storage.local import LocalDiskStorage

_MISSING = frozenset({"404", "NoSuchKey", "NotFound"})


class S3Storage:
    """`ObjectStorage` backed by an S3-compatible bucket.

    A small on-disk cache (under /tmp on Vercel) holds each object while it is being uploaded,
    scanned or served. The cache may vanish at any time; the bucket is the source of truth.
    """

    def __init__(
        self,
        *,
        cache_root: Path,
        bucket: str,
        endpoint_url: str,
        region: str,
        access_key_id: str,
        secret_access_key: str,
        secret_key: str,
        base_url: str,
        api_prefix: str,
        client: Any | None = None,
    ) -> None:
        self._bucket = bucket
        # Reuses the local adapter for key validation, size-limited streaming and link signing.
        self._cache = LocalDiskStorage(
            root=cache_root, secret_key=secret_key, base_url=base_url, api_prefix=api_prefix
        )
        self._client = client or boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            region_name=region,
            aws_access_key_id=access_key_id,
            aws_secret_access_key=secret_access_key,
            config=Config(
                signature_version="s3v4",
                # Neon supports path-style addressing only.
                s3={"addressing_style": "path"},
                # Newer SDKs add checksums by default that S3-compatible stores may reject.
                request_checksum_calculation="when_required",
                response_checksum_validation="when_required",
                retries={"max_attempts": 4, "mode": "standard"},
            ),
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
            # boto3 is blocking, so it runs in a worker thread.
            await asyncio.to_thread(
                self._client.upload_file,
                str(path),
                self._bucket,
                key,
                ExtraArgs={"ContentType": "application/octet-stream"},
            )
        except BaseException:
            path.unlink(missing_ok=True)
            raise
        return size, head

    async def delete(self, key: str) -> None:
        await self._cache.delete(key)
        # Deleting a missing object succeeds.
        await asyncio.to_thread(self._client.delete_object, Bucket=self._bucket, Key=key)

    async def materialize(self, key: str) -> Path | None:
        path = self._cache.local_path(key)
        if path.is_file():
            return path
        path.parent.mkdir(parents=True, exist_ok=True)
        # Download to a private temporary name, then rename, so a concurrent request never
        # serves a half-downloaded file.
        partial = path.with_name(f"{path.name}.{uuid.uuid4().hex}.part")
        try:
            await asyncio.to_thread(self._client.download_file, self._bucket, key, str(partial))
            os.replace(partial, path)
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") in _MISSING:
                return None
            raise
        finally:
            partial.unlink(missing_ok=True)
        return path

    def signed_url(self, *, file_id: uuid.UUID, expires_at: datetime) -> str:
        return self._cache.signed_url(file_id=file_id, expires_at=expires_at)

    def verify_signature(self, *, file_id: uuid.UUID, expires: int, signature: str) -> bool:
        return self._cache.verify_signature(file_id=file_id, expires=expires, signature=signature)
