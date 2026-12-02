from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import BigInteger, DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, UUIDPrimaryKeyMixin, utc_now
from app.database.types import enum_type


class FilePurpose(StrEnum):
    THUMBNAIL = "thumbnail"
    RESOURCE = "resource"
    SUBMISSION = "submission"


class FileStatus(StrEnum):
    PENDING = "pending"
    READY = "ready"
    FAILED = "failed"


class StoredFile(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "files"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    object_key: Mapped[str] = mapped_column(String(200), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    purpose: Mapped[FilePurpose] = mapped_column(
        enum_type(FilePurpose, "file_purpose"), index=True, nullable=False
    )
    status: Mapped[FileStatus] = mapped_column(
        enum_type(FileStatus, "file_status"),
        index=True,
        nullable=False,
        default=FileStatus.PENDING,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now(), nullable=False
    )
