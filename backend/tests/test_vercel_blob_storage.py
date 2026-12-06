"""Vercel Blob storage adapter (MEMORY D13), exercised against an in-memory fake of the SDK."""

from __future__ import annotations

import io
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import pytest
from fastapi import UploadFile

pytest.importorskip("vercel.blob")

from vercel import blob  # noqa: E402

from app.core.config import Settings  # noqa: E402
from app.integrations.storage import vercel_blob as adapter  # noqa: E402
from app.integrations.storage.local import ObjectTooLargeError, get_storage  # noqa: E402


class FakeBlobStore:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.access_seen: list[str] = []

    async def put_blob(self, pathname: str, body: bytes, *, access: str, **_: Any) -> None:
        self.access_seen.append(access)
        self.objects[pathname] = bytes(body)

    async def delete_blob(self, pathname: str) -> None:
        self.objects.pop(pathname, None)

    @asynccontextmanager
    async def stream_blob(self, pathname: str, *, access: str) -> AsyncIterator[Any]:
        self.access_seen.append(access)
        if pathname not in self.objects:
            raise blob.BlobNotFoundError()
        data = self.objects[pathname]

        async def chunks() -> AsyncIterator[bytes]:
            for start in range(0, len(data), 4):
                yield data[start : start + 4]

        yield chunks()


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch) -> FakeBlobStore:
    fake = FakeBlobStore()
    for name in ("put_blob", "delete_blob", "stream_blob"):
        monkeypatch.setattr(adapter.blob, name, getattr(fake, name))
    return fake


@pytest.fixture
def storage(tmp_path: Path, store: FakeBlobStore) -> adapter.VercelBlobStorage:
    return adapter.VercelBlobStorage(
        cache_root=tmp_path / "cache",
        access="private",
        secret_key="test-only-secret-key-at-least-thirty-two-bytes-long",
        base_url="http://testserver",
        api_prefix="/api/v1",
    )


def _key() -> str:
    return f"thumbnail/{uuid.uuid4()}"


def _upload(data: bytes) -> UploadFile:
    return UploadFile(io.BytesIO(data), filename="cover.png")


async def test_upload_survives_losing_the_local_disk(
    storage: adapter.VercelBlobStorage, store: FakeBlobStore
) -> None:
    key, data = _key(), b"\x89PNG\r\n\x1a\n" + b"x" * 100
    size, head = await storage.save_upload(key, _upload(data), max_bytes=1000)
    assert (size, head) == (len(data), data[:64])
    assert store.objects[key] == data

    # A new Vercel invocation starts with an empty /tmp: the object must come back from Blob.
    storage.local_path(key).unlink()
    path = await storage.materialize(key)
    assert path is not None and path.read_bytes() == data
    assert not list(path.parent.glob("*.part"))
    assert set(store.access_seen) == {"private"}


async def test_oversized_upload_never_reaches_the_store(
    storage: adapter.VercelBlobStorage, store: FakeBlobStore
) -> None:
    key = _key()
    with pytest.raises(ObjectTooLargeError):
        await storage.save_upload(key, _upload(b"x" * 50), max_bytes=10)
    assert store.objects == {}
    assert not storage.local_path(key).exists()


async def test_delete_and_missing_object(
    storage: adapter.VercelBlobStorage, store: FakeBlobStore
) -> None:
    key = _key()
    await storage.save_upload(key, _upload(b"%PDF-1.7 data"), max_bytes=1000)
    await storage.delete(key)
    assert store.objects == {}
    assert await storage.materialize(key) is None
    assert not list(storage.local_path(key).parent.glob("*"))


async def test_failed_store_write_leaves_no_cache_file(
    storage: adapter.VercelBlobStorage, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def boom(*_: Any, **__: Any) -> None:
        raise blob.BlobServiceNotAvailable()

    monkeypatch.setattr(adapter.blob, "put_blob", boom)
    key = _key()
    with pytest.raises(blob.BlobError):
        await storage.save_upload(key, _upload(b"%PDF-1.7 data"), max_bytes=1000)
    assert not storage.local_path(key).exists()


def test_rejects_keys_outside_the_generated_pattern(storage: adapter.VercelBlobStorage) -> None:
    with pytest.raises(ValueError):
        storage.local_path("../etc/passwd")


def test_backend_is_selected_by_setting(tmp_path: Path) -> None:
    settings = Settings(
        environment="test",
        storage_backend="vercel_blob",
        blob_cache_dir=str(tmp_path),
        secret_key="test-only-secret-key-at-least-thirty-two-bytes-long",
    )
    assert isinstance(get_storage(settings), adapter.VercelBlobStorage)
    assert not isinstance(get_storage(Settings(environment="test")), adapter.VercelBlobStorage)
