from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict, Field

from app.core.types import NonBlankStr, UTCDateTime
from app.modules.ai.models import KnowledgeStatus


class ChatRequest(BaseModel):
    """`version_id` narrows retrieval to one owned version; null searches every entitled
    version. `conversation_id` is accepted for forward compatibility; history is not stored."""

    model_config = ConfigDict(extra="forbid")

    message: NonBlankStr = Field(min_length=1, max_length=2000)
    version_id: uuid.UUID | None = None
    conversation_id: uuid.UUID | None = None


class ChatSource(BaseModel):
    version_id: uuid.UUID
    unit_id: uuid.UUID
    resource_id: uuid.UUID | None
    title: str


class ChatRecommendation(BaseModel):
    version_id: uuid.UUID
    title: str | None
    price_tzs: int


class Chat(BaseModel):
    """Shared API `Chat` DTO. `sources` lists the lessons the answer is grounded in; it is
    empty when the learner's lessons do not cover the question."""

    id: uuid.UUID
    answer: str
    sources: list[ChatSource]
    recommendations: list[ChatRecommendation]


class KnowledgeStatusResponse(BaseModel):
    status: KnowledgeStatus
    ready_count: int
    failed_count: int
    indexed_at: UTCDateTime | None = None


class ReindexResponse(BaseModel):
    status: KnowledgeStatus
