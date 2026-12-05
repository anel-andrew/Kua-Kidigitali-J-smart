from __future__ import annotations

import uuid
from enum import StrEnum

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy import true as sa_true
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.database.types import enum_type


class ResourceType(StrEnum):
    PDF = "pdf"
    VIDEO_UPLOAD = "video_upload"
    YOUTUBE = "youtube"
    DRIVE = "drive"
    TEXT = "text"


class Unit(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "units"
    __table_args__ = (
        UniqueConstraint("version_id", "position"),
        CheckConstraint("price_tzs IS NULL OR price_tzs >= 500", name="unit_price_tzs_minimum"),
    )

    version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("course_versions.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    required: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=sa_true()
    )
    # Optional standalone purchase price for individual-module checkout (>= 500 TZS, Snippe min).
    price_tzs: Mapped[int | None] = mapped_column(BigInteger, nullable=True)


class Resource(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "resources"

    unit_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("units.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    type: Mapped[ResourceType] = mapped_column(
        enum_type(ResourceType, "resource_type"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    file_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("files.id", ondelete="RESTRICT"), index=True, nullable=True
    )
    url: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    text: Mapped[str | None] = mapped_column(Text, nullable=True)
    transcript: Mapped[str | None] = mapped_column(Text, nullable=True)


class Tool(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """External tool link (Canva, Adobe, Office, Google Workspace) shared across units."""

    __tablename__ = "tools"

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    url: Mapped[str] = mapped_column(String(2000), nullable=False)


class UnitTool(Base):
    __tablename__ = "unit_tools"

    unit_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("units.id", ondelete="RESTRICT"), primary_key=True
    )
    tool_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tools.id", ondelete="RESTRICT"), primary_key=True, index=True
    )
