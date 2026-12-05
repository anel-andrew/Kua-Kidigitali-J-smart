from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.types import NonBlankStr, UTCDateTime
from app.modules.ai.models import KnowledgeStatus, MessageRole


class ChatRequest(BaseModel):
    """`version_id` narrows lesson retrieval to one owned version; null searches every entitled
    version. `conversation_id` continues an existing KUA AI thread owned by the caller."""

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


class SuggestedAction(BaseModel):
    label: str
    target_path: str
    kind: Literal["enroll", "buy", "continue_unit", "view_course", "view_assessments"]


class Chat(BaseModel):
    """Shared API `Chat` DTO returned by KUA AI (`POST /ai/chat`)."""

    id: uuid.UUID
    conversation_id: uuid.UUID
    answer: str
    sources: list[ChatSource]
    recommendations: list[ChatRecommendation]
    suggested_actions: list[SuggestedAction] = Field(default_factory=list)


class ConversationSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    version_id: uuid.UUID | None
    title: str
    created_at: UTCDateTime
    updated_at: UTCDateTime


class ConversationMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    role: MessageRole
    content: str
    sources: list[ChatSource] = Field(default_factory=list)
    recommendations: list[ChatRecommendation] = Field(default_factory=list)
    created_at: UTCDateTime


class ConversationDetail(ConversationSummary):
    messages: list[ConversationMessageOut] = Field(default_factory=list)


class KnowledgeStatusResponse(BaseModel):
    status: KnowledgeStatus
    ready_count: int
    failed_count: int
    indexed_at: UTCDateTime | None = None


class ReindexResponse(BaseModel):
    status: KnowledgeStatus
