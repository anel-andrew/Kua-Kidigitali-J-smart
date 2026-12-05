from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict, Field

from app.core.types import NonBlankStr, UTCDateTime


class TeamMember(BaseModel):
    """Public & admin `TeamMember` DTO."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    title: str
    bio: str | None = None
    photo_file_id: uuid.UUID | None = None
    photo_url: str | None = None
    user_id: uuid.UUID | None = None
    position: int
    active: bool
    created_at: UTCDateTime
    updated_at: UTCDateTime


class CreateTeamMemberRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: NonBlankStr = Field(min_length=1, max_length=200)
    title: NonBlankStr = Field(default="Timu ya Kua Kidijitali", min_length=1, max_length=200)
    bio: str | None = Field(default=None, max_length=5000)
    photo_file_id: uuid.UUID | None = None
    user_id: uuid.UUID | None = None
    position: int | None = Field(default=None, ge=1, le=10_000)
    active: bool = True


class UpdateTeamMemberRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: NonBlankStr | None = Field(default=None, min_length=1, max_length=200)
    title: NonBlankStr | None = Field(default=None, min_length=1, max_length=200)
    bio: str | None = Field(default=None, max_length=5000)
    photo_file_id: uuid.UUID | None = None
    user_id: uuid.UUID | None = None
    position: int | None = Field(default=None, ge=1, le=10_000)
    active: bool | None = None
