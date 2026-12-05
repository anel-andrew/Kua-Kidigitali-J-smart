from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict, Field

from app.core.types import NonBlankStr, UTCDateTime
from app.modules.content.models import ResourceType


class Unit(BaseModel):
    """Shared API `Unit` DTO. `locked`/`completed`/`owned` are per-learner (staff see false)."""

    id: uuid.UUID
    version_id: uuid.UUID
    title: str
    position: int
    required: bool
    price_tzs: int | None = None
    owned: bool = False
    locked: bool = False
    completed: bool = False


class CreateUnitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: NonBlankStr = Field(min_length=1, max_length=200)
    position: int | None = Field(default=None, ge=1, le=10_000)
    required: bool = True
    price_tzs: int | None = Field(default=None, ge=500, le=100_000_000)


class UpdateUnitRequest(BaseModel):
    """Changing `position` moves the unit and shifts the units in between."""

    model_config = ConfigDict(extra="forbid")

    title: NonBlankStr | None = Field(default=None, min_length=1, max_length=200)
    position: int | None = Field(default=None, ge=1, le=10_000)
    required: bool | None = None
    price_tzs: int | None = Field(default=None, ge=500, le=100_000_000)


class Resource(BaseModel):
    """Shared API `Resource` DTO."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    unit_id: uuid.UUID
    type: ResourceType
    title: str
    file_id: uuid.UUID | None
    url: str | None
    text: str | None
    transcript: str | None
    created_at: UTCDateTime
    updated_at: UTCDateTime


class CreateResourceRequest(BaseModel):
    """Fields by type: `pdf` needs `file_id`; `youtube`/`drive` need `url`; `text` needs `text`.
    Video lessons come from YouTube links (`video_upload` is disabled). `transcript` is allowed
    for video link types (`youtube`, `drive`)."""

    model_config = ConfigDict(extra="forbid")

    type: ResourceType
    title: NonBlankStr = Field(min_length=1, max_length=200)
    file_id: uuid.UUID | None = None
    url: str | None = Field(default=None, max_length=2000)
    text: str | None = Field(default=None, max_length=100_000)
    transcript: str | None = Field(default=None, max_length=100_000)


class UpdateResourceRequest(BaseModel):
    """Partial update; the type cannot change (delete and re-create instead)."""

    model_config = ConfigDict(extra="forbid")

    title: NonBlankStr | None = Field(default=None, min_length=1, max_length=200)
    file_id: uuid.UUID | None = None
    url: str | None = Field(default=None, max_length=2000)
    text: str | None = Field(default=None, max_length=100_000)
    transcript: str | None = Field(default=None, max_length=100_000)


class Tool(BaseModel):
    """Shared API `Tool` DTO."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    url: str


class CreateToolRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: NonBlankStr = Field(min_length=1, max_length=120)
    url: str = Field(min_length=1, max_length=2000)


class UpdateToolRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: NonBlankStr | None = Field(default=None, min_length=1, max_length=120)
    url: str | None = Field(default=None, min_length=1, max_length=2000)


class UnitToolsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tool_ids: list[uuid.UUID] = Field(max_length=50)
