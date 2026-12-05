from __future__ import annotations

import re
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.types import NonBlankStr, UTCDateTime
from app.modules.courses.models import AccessType, VersionStatus, VersionStructure

SNIPPE_MIN_PRICE_TZS = 500
_TAG_PATTERN = re.compile(r"^[\w .+#&-]{1,50}$")


def clean_tags(values: list[str]) -> list[str]:
    """Lower-case, de-duplicate and validate tags (used for catalogue filters and matching)."""
    cleaned: list[str] = []
    seen: set[str] = set()
    for raw in values:
        tag = " ".join(raw.split()).lower()
        if not tag:
            continue
        if not _TAG_PATTERN.fullmatch(tag):
            raise ValueError(
                "Tags may use letters, digits, spaces and . + # & - only (max 50 characters)."
            )
        if tag not in seen:
            seen.add(tag)
            cleaned.append(tag)
    if len(cleaned) > 20:
        raise ValueError("At most 20 tags are allowed.")
    return cleaned


def price_field_errors(access_type: AccessType, price_tzs: int) -> dict[str, str]:
    if access_type == AccessType.FREE and price_tzs != 0:
        return {"price_tzs": "Free versions must have price_tzs 0."}
    if access_type == AccessType.PAID and price_tzs < SNIPPE_MIN_PRICE_TZS:
        return {
            "price_tzs": f"Paid versions must cost at least {SNIPPE_MIN_PRICE_TZS} TZS "
            "(the Snippe minimum)."
        }
    return {}


class CreateCourseRequest(BaseModel):
    """Create a course and its first draft version (`POST /courses`)."""

    model_config = ConfigDict(extra="forbid")

    title: NonBlankStr = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=20000)
    thumbnail_file_id: uuid.UUID | None = None
    tags: list[str] = Field(default_factory=list, max_length=50)
    structure: VersionStructure = VersionStructure.MODULAR
    access_type: AccessType = AccessType.FREE
    price_tzs: int = Field(default=0, ge=0, le=100_000_000)
    release_notes: str | None = Field(default=None, max_length=5000)

    @field_validator("tags")
    @classmethod
    def validate_tags(cls, value: list[str]) -> list[str]:
        return clean_tags(value)


class UpdateVersionRequest(BaseModel):
    """Partial update of a version (`PATCH /versions/{id}`); only sent fields change."""

    model_config = ConfigDict(extra="forbid")

    title: NonBlankStr | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=20000)
    thumbnail_file_id: uuid.UUID | None = None
    tags: list[str] | None = Field(default=None, max_length=50)
    structure: VersionStructure | None = None
    access_type: AccessType | None = None
    price_tzs: int | None = Field(default=None, ge=0, le=100_000_000)
    release_notes: str | None = Field(default=None, max_length=5000)

    @field_validator("tags")
    @classmethod
    def validate_tags(cls, value: list[str] | None) -> list[str] | None:
        return None if value is None else clean_tags(value)


class AssignTutorsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tutor_ids: list[uuid.UUID] = Field(max_length=50)


class Version(BaseModel):
    """Shared API `Version` DTO."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    course_id: uuid.UUID
    version_number: int
    title: str | None
    description: str | None
    thumbnail_file_id: uuid.UUID | None
    access_type: AccessType
    price_tzs: int
    status: VersionStatus
    tags: list[str]
    structure: VersionStructure
    release_notes: str | None
    published_at: UTCDateTime | None
    created_at: UTCDateTime
    updated_at: UTCDateTime


class OutlineItem(BaseModel):
    unit_id: uuid.UUID
    position: int
    title: str
    price_tzs: int | None = None


class VersionSummary(Version):
    """Version plus catalogue fields (`owned`, `public_outline`, `thumbnail_url`)."""

    owned: bool = False
    public_outline: list[OutlineItem] = Field(default_factory=list)
    thumbnail_url: str | None = None
