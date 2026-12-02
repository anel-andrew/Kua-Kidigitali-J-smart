from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict

from app.core.types import UTCDateTime
from app.modules.files.models import FilePurpose, FileStatus


class File(BaseModel):
    """Shared API `File` DTO (metadata only; content is fetched through a signed URL)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    mime_type: str
    size_bytes: int
    purpose: FilePurpose
    status: FileStatus
    created_at: UTCDateTime


class FileAccess(BaseModel):
    """Short-lived signed URL for downloading a file's content."""

    url: str
    expires_at: UTCDateTime
