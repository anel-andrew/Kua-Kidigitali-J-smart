from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, StringArray, TimestampMixin, UUIDPrimaryKeyMixin, utc_now
from app.database.types import enum_type


class VersionStructure(StrEnum):
    STANDALONE = "standalone"
    MODULAR = "modular"


class AccessType(StrEnum):
    FREE = "free"
    PAID = "paid"


class VersionStatus(StrEnum):
    DRAFT = "draft"
    PUBLISHED = "published"
    ARCHIVED = "archived"


class Course(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Parent record grouping a course's versions (editions) and its tutor assignments."""

    __tablename__ = "courses"

    created_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=False
    )


class CourseTutor(Base):
    __tablename__ = "course_tutors"

    course_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("courses.id", ondelete="RESTRICT"), primary_key=True
    )
    tutor_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), primary_key=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now(), nullable=False
    )


class CourseVersion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A purchasable, independently enrolled edition of a course.

    A new version starts blank: only `course_id` and `version_number` are set.
    """

    __tablename__ = "course_versions"
    __table_args__ = (
        UniqueConstraint("course_id", "version_number"),
        CheckConstraint("price_tzs >= 0", name="price_tzs_non_negative"),
        CheckConstraint("version_number >= 1", name="version_number_positive"),
    )

    course_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("courses.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str | None] = mapped_column(String(200), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    thumbnail_file_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("files.id", ondelete="RESTRICT"), index=True, nullable=True
    )
    tags: Mapped[list[str]] = mapped_column(StringArray, nullable=False, default=list)
    structure: Mapped[VersionStructure] = mapped_column(
        enum_type(VersionStructure, "version_structure"),
        nullable=False,
        default=VersionStructure.MODULAR,
    )
    access_type: Mapped[AccessType] = mapped_column(
        enum_type(AccessType, "access_type"), nullable=False, default=AccessType.FREE
    )
    price_tzs: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    status: Mapped[VersionStatus] = mapped_column(
        enum_type(VersionStatus, "version_status"),
        index=True,
        nullable=False,
        default=VersionStatus.DRAFT,
    )
    release_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
