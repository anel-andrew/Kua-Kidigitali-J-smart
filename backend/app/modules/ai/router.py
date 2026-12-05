from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.core.config import Settings, get_settings
from app.core.pagination import PageParams, PaginatedResponse, get_page_params
from app.core.permissions import get_current_user
from app.database.session import DbSession
from app.integrations.ai.providers import (
    ChatProvider,
    EmbeddingProvider,
    get_chat_provider,
    get_embedding_provider,
)
from app.integrations.storage.local import StorageDep
from app.modules.ai.schemas import (
    Chat,
    ChatRequest,
    ConversationDetail,
    ConversationSummary,
    KnowledgeStatusResponse,
    ReindexResponse,
)
from app.modules.ai.service import AIService
from app.modules.auth.models import User as UserModel
from app.modules.courses.schemas import VersionSummary

router = APIRouter(tags=["ai"])


def get_ai_service(
    db: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
    storage: StorageDep,
    embeddings: Annotated[EmbeddingProvider, Depends(get_embedding_provider)],
    tutor: Annotated[ChatProvider, Depends(get_chat_provider)],
) -> AIService:
    return AIService(db, settings, storage, embeddings, tutor)


ServiceDep = Annotated[AIService, Depends(get_ai_service)]
CurrentUserDep = Annotated[UserModel, Depends(get_current_user)]
PageParamsDep = Annotated[PageParams, Depends(get_page_params)]


@router.post(
    "/ai/chat",
    response_model=Chat,
    summary="Ask KUA AI: platform guide, courses, progress, practice quizzes, and unlocked lessons",
)
async def chat(payload: ChatRequest, actor: CurrentUserDep, service: ServiceDep) -> Chat:
    return await service.chat(actor, payload)


@router.get(
    "/ai/conversations",
    response_model=PaginatedResponse[ConversationSummary],
    summary="List the caller's KUA AI conversations",
)
async def list_conversations(
    params: PageParamsDep,
    actor: CurrentUserDep,
    service: ServiceDep,
    version_id: Annotated[uuid.UUID | None, Query()] = None,
) -> PaginatedResponse[ConversationSummary]:
    return await service.list_conversations(actor, params=params, version_id=version_id)


@router.get(
    "/ai/conversations/{id}",
    response_model=ConversationDetail,
    summary="Get one KUA AI conversation with message history (owner only)",
)
async def get_conversation(
    id: uuid.UUID, actor: CurrentUserDep, service: ServiceDep
) -> ConversationDetail:
    return await service.get_conversation(actor, id)


@router.delete(
    "/ai/conversations/{id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete one KUA AI conversation (owner only)",
)
async def delete_conversation(id: uuid.UUID, actor: CurrentUserDep, service: ServiceDep) -> None:
    await service.delete_conversation(actor, id)


@router.get(
    "/recommendations",
    response_model=PaginatedResponse[VersionSummary],
    summary="Courses the caller does not own, ranked by interests (public metadata only)",
)
async def recommendations(
    params: PageParamsDep, actor: CurrentUserDep, service: ServiceDep
) -> PaginatedResponse[VersionSummary]:
    return await service.recommendations(actor, params=params)


@router.get(
    "/versions/{id}/knowledge-status",
    response_model=KnowledgeStatusResponse,
    summary="AI index status of a version (course staff)",
)
async def knowledge_status(
    id: uuid.UUID, actor: CurrentUserDep, service: ServiceDep
) -> KnowledgeStatusResponse:
    return await service.knowledge_status(actor, id)


@router.post(
    "/versions/{id}/knowledge-reindex",
    response_model=ReindexResponse,
    summary="Rebuild a version's AI index from text, PDFs, and video transcripts (staff)",
)
async def knowledge_reindex(
    id: uuid.UUID, actor: CurrentUserDep, service: ServiceDep
) -> ReindexResponse:
    return await service.reindex(actor, id)
