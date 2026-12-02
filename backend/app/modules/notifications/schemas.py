from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict, Field

from app.core.types import NonBlankStr, UTCDateTime
from app.modules.notifications.models import NotificationType


class Notification(BaseModel):
    """Shared API `Notification` DTO. `target_path` is an in-app path for the frontend."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    type: NotificationType
    title: str
    message: str
    target_path: str | None
    read_at: UTCDateTime | None
    created_at: UTCDateTime


class MarkNotificationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    read: bool


class TargetedSupportRequest(BaseModel):
    """Support message from course staff to learners enrolled in one version."""

    model_config = ConfigDict(extra="forbid")

    version_id: uuid.UUID
    learner_ids: list[uuid.UUID] = Field(min_length=1, max_length=500)
    title: NonBlankStr = Field(min_length=1, max_length=200)
    message: NonBlankStr = Field(min_length=1, max_length=5000)


class TargetedSupportResponse(BaseModel):
    sent_count: int
