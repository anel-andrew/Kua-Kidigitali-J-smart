"""S3-compatible storage adapter (Neon Object Storage, MEMORY D13) against an in-memory fake."""

from __future__ import annotations

import io
import uuid
from pathlib import Path
from typing import Any

import pytest
from fastapi import UploadFile

pytest.importorskip("boto3")

from botocore.exceptions import ClientError  # noqa: E402
from pydantic import ValidationError  # noqa: E402

from app.core.config import Settings  # noqa: E402
from app.integrations.storage.local import ObjectTooLargeError, get_storage  # noqa: E402
from app.integrations.storage.s3 import S3Storage  # noqa: E402

SECRET = "test-only-secret-key-at-least-thirty-two-bytes-long"


def _error(code: str, operation: str) -> ClientError:
    return ClientError({"Error": {"Code": code, "Message": code}}, operation)


class FakeS3Client:
    """The three boto3 calls the adapter makes, over a dict."""

    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], bytes] = {}
        self.fail_with: str | None = None

    def upload_file(self, filename: str, bucket: str, key: str, ExtraArgs: Any = None) -> None:
        if self.fail_with:
            raise _error(self.fail_with, "PutObject")
        self.objects[(bucket, key)] = Path(filename).read_bytes()

    def download_file(self, bucket: str, key: str, filename: str) -> None:
        if self.fail_with:
            raise _error(self.fail_with, "GetObject")
        if (bucket, key) not in self.objects:
            raise _error("404", "HeadObject")
        Path(filename).write_bytes(self.objects[(bucket, key)])

    def delete_object(self, Bucket: str, Key: str) -> None:
        self.objects.pop((Bucket, Key), None)


@pytest.fixture
def client() -> FakeS3Client:
    return FakeS3Client()


@pytest.fixture
def storage(tmp_path: Path, client: FakeS3Client) -> S3Storage:
    return S3Storage(
        cache_root=tmp_path / "cache",
        bucket="media",
        endpoint_url="https://br-example.storage.invalid",
        region="us-east-2",
        access_key_id="test",
        secret_access_key="test",
        secret_key=SECRET,
        base_url="http://testserver",
        api_prefix="/api/v1",
        client=client,
    )


def _key() -> str:
    return f"thumbnail/{uuid.uuid4()}"


def _upload(data: bytes) -> UploadFile:
    return UploadFile(io.BytesIO(data), filename="cover.png")


async def test_upload_survives_losing_the_local_disk(
    storage: S3Storage, client: FakeS3Client
) -> None:
    key, data = _key(), b"\x89PNG\r\n\x1a\n" + b"x" * 100
    size, head = await storage.save_upload(key, _upload(data), max_bytes=1000)
    assert (size, head) == (len(data), data[:64])
    assert client.objects[("media", key)] == data

    # A new Vercel invocation starts with an empty /tmp: the object must come back from S3.
    storage.local_path(key).unlink()
    path = await storage.materialize(key)
    assert path is not None and path.read_bytes() == data
    assert not list(path.parent.glob("*.part"))


async def test_oversized_upload_never_reaches_the_bucket(
    storage: S3Storage, client: FakeS3Client
) -> None:
    key = _key()
    with pytest.raises(ObjectTooLargeError):
        await storage.save_upload(key, _upload(b"x" * 50), max_bytes=10)
    assert client.objects == {}
    assert not storage.local_path(key).exists()


async def test_delete_and_missing_object(storage: S3Storage, client: FakeS3Client) -> None:
    key = _key()
    await storage.save_upload(key, _upload(b"%PDF-1.7 data"), max_bytes=1000)
    await storage.delete(key)
    assert client.objects == {}
    assert await storage.materialize(key) is None
    assert not list(storage.local_path(key).parent.glob("*"))


async def test_bucket_errors_are_not_mistaken_for_a_missing_file(
    storage: S3Storage, client: FakeS3Client
) -> None:
    key = _key()
    await storage.save_upload(key, _upload(b"%PDF-1.7 data"), max_bytes=1000)
    storage.local_path(key).unlink()
    client.fail_with = "AccessDenied"
    with pytest.raises(ClientError):
        await storage.materialize(key)
    assert not list(storage.local_path(key).parent.glob("*"))

    with pytest.raises(ClientError):
        await storage.save_upload(_key(), _upload(b"%PDF-1.7 data"), max_bytes=1000)
    assert not list(storage.local_path(key).parent.glob("*"))


def test_backend_is_selected_by_setting_and_needs_its_settings(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="STORAGE_S3_ENDPOINT_URL"):
        Settings(environment="test", storage_backend="s3", storage_bucket="media", _env_file=None)

    settings = Settings(
        environment="test",
        storage_backend="s3",
        storage_bucket="media",
        storage_s3_endpoint_url="https://br-example.storage.invalid",
        storage_s3_region="us-east-2",
        storage_s3_access_key_id="test",
        storage_s3_secret_access_key="test",
        blob_cache_dir=str(tmp_path),
        secret_key=SECRET,
        _env_file=None,
    )
    assert isinstance(get_storage(settings), S3Storage)
