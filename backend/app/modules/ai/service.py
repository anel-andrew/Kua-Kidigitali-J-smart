"""BE-10 / BE-13 KUA AI assistant & tutor and BE-12 recommendations.

Security (CLAUDE.md rule 6, SECURITY.md §6):
- The set of versions and unlocked units a learner may read is computed on the server and applied
  in SQL *before* any text reaches a provider.
- Public catalogue metadata (free/paid, prices, outlines) is used for platform guidance and
  recommendations, never draft/archived unowned courses or protected lesson bodies.
- Practice quizzes are strictly conversational and ungraded (CLAUDE.md rule 8); KUA AI never
  mutates official assessments, submissions, grades, or enrollments or reads `Option.correct`.
- Conversations are strictly isolated to `user_id == actor.id` (404 on foreign IDs).
"""

from __future__ import annotations

import math
import re
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from fastapi import status
from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError, ErrorCode
from app.core.pagination import PageParams, PaginatedResponse, paginate
from app.core.permissions import ActorProtocol, UserRole, ensure_active_user
from app.database.base import utc_now
from app.integrations.ai.providers import (
    AIUnavailableError,
    ChatProvider,
    ChatTurn,
    EmbeddingProvider,
    Passage,
)
from app.integrations.storage.local import ObjectStorage
from app.modules.ai.models import (
    Conversation,
    ConversationMessage,
    KnowledgeChunk,
    KnowledgeIndex,
    KnowledgeStatus,
    MessageRole,
)
from app.modules.ai.schemas import (
    Chat,
    ChatRecommendation,
    ChatRequest,
    ChatSource,
    ConversationDetail,
    ConversationMessageOut,
    ConversationSummary,
    KnowledgeStatusResponse,
    ReindexResponse,
    SuggestedAction,
)
from app.modules.ai.tools import TOOL_DEFINITIONS, KuaAIToolkit, extract_pdf_text
from app.modules.content.models import Resource, ResourceType, Unit
from app.modules.courses.access import ensure_course_staff, get_version_or_404
from app.modules.courses.models import AccessType, CourseVersion, VersionStatus
from app.modules.courses.schemas import VersionSummary
from app.modules.courses.service import CourseService
from app.modules.files.models import FileStatus, StoredFile
from app.modules.progress.models import Enrollment, UnitEntitlement
from app.modules.progress.service import unit_states

NO_MATERIAL = (
    "Samahani, sijapata jibu la swali hili katika masomo yako. Jaribu kuuliza kwa namna "
    "nyingine, au angalia kozi zinazopendekezwa."
)
REFUSED = "Samahani, siwezi kujibu swali hili."
_CHUNK_CHARS = 1200
_WORD = re.compile(r"\w+", re.UNICODE)

# Keywords indicating platform guidance, catalogue/pricing, progress tracking, access/payments,
# or interactive study-practice quiz intents (Swahili + English).
_ASSISTANT_INTENT_TOKENS = frozenset(
    {
        "kua",
        "kidijitali",
        "jukwaa",
        "platform",
        "kozi",
        "course",
        "courses",
        "bure",
        "free",
        "kulipia",
        "lipia",
        "paid",
        "bei",
        "price",
        "tzs",
        "malipo",
        "payment",
        "payments",
        "snippe",
        "mpesa",
        "airtel",
        "jiunge",
        "enroll",
        "enrol",
        "access",
        "ufikiaji",
        "pendekeza",
        "mapendekezo",
        "recommend",
        "recommendation",
        "recommendations",
        "maendeleo",
        "progress",
        "alama",
        "grade",
        "grades",
        "mtihani",
        "mitihani",
        "jaribio",
        "majaribio",
        "quiz",
        "assessment",
        "assessments",
        "kazi",
        "deadline",
        "imefungwa",
        "locked",
        "unlock",
        "nipime",
        "mazoezi",
        "practice",
        "maswali",
        "uelewa",
        "msaada",
        "help",
        "habari",
        "mambo",
        "shikamoo",
        "hello",
        "hi",
        "naanzaje",
        "kuanza",
    }
)


def is_assistant_intent(message: str) -> bool:
    tokens = {w.lower() for w in _WORD.findall(message)}
    return bool(tokens & _ASSISTANT_INTENT_TOKENS)


def chunk_text(text: str, size: int = _CHUNK_CHARS) -> list[str]:
    """Split on paragraphs, packing them into pieces of at most `size` characters."""
    pieces: list[str] = []
    current = ""
    for paragraph in (part.strip() for part in re.split(r"\n\s*\n", text)):
        if not paragraph:
            continue
        while len(paragraph) > size:
            if current:
                pieces.append(current)
                current = ""
            pieces.append(paragraph[:size])
            paragraph = paragraph[size:]
        if current and len(current) + len(paragraph) + 2 > size:
            pieces.append(current)
            current = ""
        current = f"{current}\n\n{paragraph}" if current else paragraph
    if current:
        pieces.append(current)
    return pieces


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    if len(a) != len(b) or not a:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


def words(text: str) -> set[str]:
    return {word.lower() for word in _WORD.findall(text) if len(word) > 2}


@dataclass(slots=True)
class _Piece:
    unit_id: uuid.UUID
    resource_id: uuid.UUID | None
    title: str
    text: str


class AIService:
    def __init__(
        self,
        db: AsyncSession,
        settings: Settings,
        storage: ObjectStorage,
        embeddings: EmbeddingProvider,
        tutor: ChatProvider,
    ) -> None:
        self.db = db
        self.settings = settings
        self.storage = storage
        self.courses = CourseService(db, settings, storage)
        self.embeddings = embeddings
        self.tutor = tutor

    # ------------------------------------------------------------- indexing

    async def _pieces(self, version_id: uuid.UUID) -> tuple[list[_Piece], int]:
        rows = await self.db.execute(
            select(Unit, Resource)
            .join(Resource, Resource.unit_id == Unit.id)
            .where(Unit.version_id == version_id)
            .order_by(Unit.position, Resource.created_at, Resource.id)
        )
        pieces: list[_Piece] = []
        skipped = 0
        for unit, resource in rows.all():
            body: str | None = None
            if resource.type == ResourceType.TEXT and resource.text:
                body = resource.text
            elif resource.type == ResourceType.PDF and resource.file_id is not None:
                stored = await self.db.get(StoredFile, resource.file_id)
                if stored is not None and stored.status == FileStatus.READY:
                    pdf_path = await self.storage.materialize(stored.object_key)
                    if pdf_path is not None:
                        body = extract_pdf_text(pdf_path)
            elif resource.transcript:
                body = resource.transcript

            if not body:
                skipped += 1
                continue
            title = f"{unit.title}: {resource.title}"
            for part in chunk_text(body):
                pieces.append(_Piece(unit.id, resource.id, title, part))
        return pieces, skipped

    async def reindex(self, actor: ActorProtocol, version_id: uuid.UUID) -> ReindexResponse:
        version = await get_version_or_404(self.db, version_id)
        await ensure_course_staff(self.db, actor, version.course_id)
        pieces, skipped = await self._pieces(version.id)
        index = await self.db.get(KnowledgeIndex, version.id)
        if index is None:
            index = KnowledgeIndex(version_id=version.id, status=KnowledgeStatus.PENDING)
            self.db.add(index)
        try:
            vectors = (
                await self.embeddings.embed([p.text for p in pieces], input_type="document")
                if pieces
                else []
            )
        except AIUnavailableError as exc:
            index.status = KnowledgeStatus.FAILED
            await self.db.commit()  # keep the failed status; existing chunks stay searchable
            raise AppError(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                code=ErrorCode.PROVIDER_UNAVAILABLE,
                message="The AI provider is unavailable. Try reindexing later.",
            ) from exc
        await self.db.execute(delete(KnowledgeChunk).where(KnowledgeChunk.version_id == version.id))
        for position, (piece, vector) in enumerate(zip(pieces, vectors, strict=True)):
            self.db.add(
                KnowledgeChunk(
                    version_id=version.id,
                    unit_id=piece.unit_id,
                    resource_id=piece.resource_id,
                    title=piece.title[:300],
                    position=position,
                    text=piece.text,
                    embedding=vector,
                )
            )
        index.status = KnowledgeStatus.READY
        index.ready_count = len(pieces)
        index.failed_count = skipped
        index.indexed_at = utc_now()
        await self.db.flush()
        return ReindexResponse(status=index.status)

    async def knowledge_status(
        self, actor: ActorProtocol, version_id: uuid.UUID
    ) -> KnowledgeStatusResponse:
        version = await get_version_or_404(self.db, version_id)
        await ensure_course_staff(self.db, actor, version.course_id)
        index = await self.db.get(KnowledgeIndex, version.id)
        if index is None:
            return KnowledgeStatusResponse(
                status=KnowledgeStatus.PENDING, ready_count=0, failed_count=0
            )
        return KnowledgeStatusResponse(
            status=index.status,
            ready_count=index.ready_count,
            failed_count=index.failed_count,
            indexed_at=index.indexed_at,
        )

    # ------------------------------------------------------- conversations

    async def _get_or_create_conversation(
        self,
        actor: ActorProtocol,
        *,
        conversation_id: uuid.UUID | None,
        version_id: uuid.UUID | None,
        first_message: str,
    ) -> tuple[Conversation, list[ChatTurn]]:
        if conversation_id is not None:
            conv = await self.db.get(Conversation, conversation_id)
            if conv is None or conv.user_id != actor.id:
                raise AppError(
                    status_code=status.HTTP_404_NOT_FOUND,
                    code=ErrorCode.NOT_FOUND,
                    message="Conversation not found.",
                )
            rows = (
                (
                    await self.db.execute(
                        select(ConversationMessage)
                        .where(ConversationMessage.conversation_id == conv.id)
                        .order_by(
                            ConversationMessage.created_at.asc(), ConversationMessage.id.asc()
                        )
                    )
                )
                .scalars()
                .all()
            )
            history = [
                ChatTurn(role=msg.role.value, content=msg.content)  # type: ignore[arg-type]
                for msg in rows[-10:]
            ]
            return conv, history

        title = " ".join(first_message.split())[:120] or "Mazungumzo na KUA AI"
        conv = Conversation(user_id=actor.id, version_id=version_id, title=title)
        self.db.add(conv)
        await self.db.flush()
        return conv, []

    async def _persist_turn(
        self,
        conversation: Conversation,
        *,
        user_message: str,
        answer: str,
        sources: list[ChatSource],
        recommendations: list[ChatRecommendation],
    ) -> uuid.UUID:
        self.db.add(
            ConversationMessage(
                conversation_id=conversation.id,
                role=MessageRole.USER,
                content=user_message,
                sources=[],
                recommendations=[],
            )
        )
        assistant_msg = ConversationMessage(
            conversation_id=conversation.id,
            role=MessageRole.ASSISTANT,
            content=answer,
            sources=[s.model_dump(mode="json") for s in sources],
            recommendations=[r.model_dump(mode="json") for r in recommendations],
        )
        self.db.add(assistant_msg)
        conversation.updated_at = utc_now()
        await self.db.flush()
        return assistant_msg.id

    async def list_conversations(
        self,
        actor: ActorProtocol,
        *,
        params: PageParams,
        version_id: uuid.UUID | None = None,
    ) -> PaginatedResponse[ConversationSummary]:
        ensure_active_user(actor)
        base = select(Conversation).where(Conversation.user_id == actor.id)
        if version_id is not None:
            base = base.where(Conversation.version_id == version_id)
        total = int(await self.db.scalar(select(func.count()).select_from(base.subquery())) or 0)
        rows = (
            (
                await self.db.execute(
                    base.order_by(Conversation.updated_at.desc(), Conversation.id)
                    .offset(params.offset)
                    .limit(params.page_size)
                )
            )
            .scalars()
            .all()
        )
        return paginate(
            [ConversationSummary.model_validate(row) for row in rows],
            total=total,
            params=params,
        )

    async def get_conversation(
        self, actor: ActorProtocol, conversation_id: uuid.UUID
    ) -> ConversationDetail:
        ensure_active_user(actor)
        conv = await self.db.get(Conversation, conversation_id)
        if conv is None or conv.user_id != actor.id:
            raise AppError(
                status_code=status.HTTP_404_NOT_FOUND,
                code=ErrorCode.NOT_FOUND,
                message="Conversation not found.",
            )
        msgs = (
            (
                await self.db.execute(
                    select(ConversationMessage)
                    .where(ConversationMessage.conversation_id == conv.id)
                    .order_by(ConversationMessage.created_at.asc(), ConversationMessage.id.asc())
                )
            )
            .scalars()
            .all()
        )
        return ConversationDetail(
            **ConversationSummary.model_validate(conv).model_dump(),
            messages=[ConversationMessageOut.model_validate(m) for m in msgs],
        )

    async def delete_conversation(self, actor: ActorProtocol, conversation_id: uuid.UUID) -> None:
        ensure_active_user(actor)
        conv = await self.db.get(Conversation, conversation_id)
        if conv is None or conv.user_id != actor.id:
            raise AppError(
                status_code=status.HTTP_404_NOT_FOUND,
                code=ErrorCode.NOT_FOUND,
                message="Conversation not found.",
            )
        await self.db.delete(conv)
        await self.db.flush()

    # ------------------------------------------------------------- retrieval

    async def _scope(
        self, actor: ActorProtocol, version_id: uuid.UUID | None
    ) -> dict[uuid.UUID, set[uuid.UUID]]:
        """Versions -> unit IDs this actor may read, computed only from server-side records."""
        if actor.role == UserRole.LEARNER:
            stmt = select(Enrollment).where(Enrollment.learner_id == actor.id)
            if version_id is not None:
                stmt = stmt.where(Enrollment.version_id == version_id)
            enrollments = list((await self.db.execute(stmt)).scalars().all())
            ent_stmt = select(UnitEntitlement).where(UnitEntitlement.learner_id == actor.id)
            if version_id is not None:
                ent_stmt = ent_stmt.where(UnitEntitlement.version_id == version_id)
            unit_ents = list((await self.db.execute(ent_stmt)).scalars().all())
            if version_id is not None and not enrollments and not unit_ents:
                raise AppError(
                    status_code=status.HTTP_403_FORBIDDEN,
                    code=ErrorCode.FORBIDDEN,
                    message="Enrol in this course to ask about it.",
                )
            scope: dict[uuid.UUID, set[uuid.UUID]] = {}
            for enrollment in enrollments:
                states = await unit_states(self.db, enrollment.version_id, enrollment)
                scope[enrollment.version_id] = {s.unit.id for s in states if not s.locked}
            for ent in unit_ents:
                scope.setdefault(ent.version_id, set()).add(ent.unit_id)
            return scope
        if version_id is None:
            return {}  # staff ask within one of their courses
        version = await get_version_or_404(self.db, version_id)
        await ensure_course_staff(self.db, actor, version.course_id)
        unit_ids = (
            (await self.db.execute(select(Unit.id).where(Unit.version_id == version.id)))
            .scalars()
            .all()
        )
        return {version.id: set(unit_ids)}

    async def _candidates(self, scope: dict[uuid.UUID, set[uuid.UUID]]) -> list[KnowledgeChunk]:
        clauses = [
            and_(KnowledgeChunk.version_id == version_id, KnowledgeChunk.unit_id.in_(unit_ids))
            for version_id, unit_ids in scope.items()
            if unit_ids
        ]
        if not clauses:
            return []
        rows = await self.db.execute(select(KnowledgeChunk).where(or_(*clauses)))
        return list(rows.scalars().all())

    async def _rank_chunks(
        self, query: str, candidates: Sequence[KnowledgeChunk]
    ) -> list[KnowledgeChunk]:
        if not candidates:
            return []
        [query_vector] = await self.embeddings.embed([query], input_type="query")
        ranked = sorted(
            ((cosine(query_vector, chunk.embedding), chunk) for chunk in candidates),
            key=lambda item: item[0],
            reverse=True,
        )
        return [
            chunk
            for score, chunk in ranked[: self.settings.ai_top_k]
            if score >= self.settings.ai_min_similarity
        ]

    @staticmethod
    def _suggested_actions_for(rec_versions: Sequence[CourseVersion]) -> list[SuggestedAction]:
        actions: list[SuggestedAction] = []
        for item in rec_versions[:3]:
            if item.access_type == AccessType.FREE:
                actions.append(
                    SuggestedAction(
                        label=f"Jiunge Bure: {item.title or 'Kozi'}",
                        target_path=f"/versions/{item.id}",
                        kind="enroll",
                    )
                )
            else:
                actions.append(
                    SuggestedAction(
                        label=f"Angalia / Lipia ({item.price_tzs} TZS): {item.title or 'Kozi'}",
                        target_path=f"/versions/{item.id}",
                        kind="buy",
                    )
                )
        return actions

    async def chat(self, actor: ActorProtocol, data: ChatRequest) -> Chat:
        ensure_active_user(actor)
        scope = await self._scope(actor, data.version_id)
        conversation, history = await self._get_or_create_conversation(
            actor,
            conversation_id=data.conversation_id,
            version_id=data.version_id,
            first_message=data.message,
        )
        candidates = await self._candidates(scope)
        rec_versions = await self._recommended(actor, words(data.message), limit=3)
        recommendations = [
            ChatRecommendation(version_id=item.id, title=item.title, price_tzs=item.price_tzs)
            for item in rec_versions
        ]
        suggested_actions = self._suggested_actions_for(rec_versions)
        assistant_intent = is_assistant_intent(data.message)
        supports_agent = callable(getattr(self.tutor, "respond", None))

        if not candidates and not (assistant_intent and supports_agent):
            msg_id = await self._persist_turn(
                conversation,
                user_message=data.message,
                answer=NO_MATERIAL,
                sources=[],
                recommendations=recommendations,
            )
            return Chat(
                id=msg_id,
                conversation_id=conversation.id,
                answer=NO_MATERIAL,
                sources=[],
                recommendations=recommendations,
                suggested_actions=suggested_actions,
            )

        tool_chunks: list[KnowledgeChunk] = []

        async def _search_lessons_tool(query: str) -> list[dict[str, Any]]:
            found = await self._rank_chunks(query, candidates)
            tool_chunks.extend(found)
            return [
                {
                    "title": c.title,
                    "version_id": str(c.version_id),
                    "unit_id": str(c.unit_id),
                    "text": c.text,
                }
                for c in found
            ]

        toolkit = KuaAIToolkit(
            db=self.db,
            actor=actor,
            courses=self.courses,
            search_lessons=_search_lessons_tool,
            scoped_version_id=data.version_id,
        )

        try:
            chosen = await self._rank_chunks(data.message, candidates) if candidates else []
            if not chosen and not (assistant_intent and supports_agent):
                msg_id = await self._persist_turn(
                    conversation,
                    user_message=data.message,
                    answer=NO_MATERIAL,
                    sources=[],
                    recommendations=recommendations,
                )
                return Chat(
                    id=msg_id,
                    conversation_id=conversation.id,
                    answer=NO_MATERIAL,
                    sources=[],
                    recommendations=recommendations,
                    suggested_actions=suggested_actions,
                )

            passages = [Passage(title=chunk.title, text=chunk.text) for chunk in chosen]
            if supports_agent:
                reply = await self.tutor.respond(  # type: ignore[attr-defined]
                    question=data.message,
                    passages=passages,
                    history=history,
                    tools=TOOL_DEFINITIONS,
                    tool_executor=toolkit.execute,
                )
            else:
                reply = await self.tutor.answer(question=data.message, passages=passages)
        except AIUnavailableError as exc:
            raise AppError(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                code=ErrorCode.PROVIDER_UNAVAILABLE,
                message="The AI tutor is unavailable right now. Please try again later.",
            ) from exc

        if reply.refused or not reply.text:
            text = REFUSED if reply.refused else NO_MATERIAL
            msg_id = await self._persist_turn(
                conversation,
                user_message=data.message,
                answer=text,
                sources=[],
                recommendations=recommendations,
            )
            return Chat(
                id=msg_id,
                conversation_id=conversation.id,
                answer=text,
                sources=[],
                recommendations=recommendations,
                suggested_actions=suggested_actions,
            )

        cited = [chosen[i] for i in sorted(reply.cited) if 0 <= i < len(chosen)] or (
            chosen if chosen else tool_chunks
        )
        sources_map: dict[tuple[uuid.UUID, uuid.UUID | None], ChatSource] = {}
        for chunk in cited:
            sources_map.setdefault(
                (chunk.unit_id, chunk.resource_id),
                ChatSource(
                    version_id=chunk.version_id,
                    unit_id=chunk.unit_id,
                    resource_id=chunk.resource_id,
                    title=chunk.title,
                ),
            )
        sources_list = list(sources_map.values())
        msg_id = await self._persist_turn(
            conversation,
            user_message=data.message,
            answer=reply.text,
            sources=sources_list,
            recommendations=recommendations,
        )
        return Chat(
            id=msg_id,
            conversation_id=conversation.id,
            answer=reply.text,
            sources=sources_list,
            recommendations=recommendations,
            suggested_actions=suggested_actions,
        )

    # ------------------------------------------------------- recommendations

    async def _recommended(
        self, actor: ActorProtocol, query_words: set[str], *, limit: int | None = None
    ) -> list[CourseVersion]:
        """Latest published editions the actor does not own, ranked by interest and tag
        overlap. Uses public catalogue metadata only."""
        latest = (
            select(
                CourseVersion.course_id,
                func.max(CourseVersion.version_number).label("number"),
            )
            .where(CourseVersion.status == VersionStatus.PUBLISHED)
            .group_by(CourseVersion.course_id)
            .subquery()
        )
        versions = list(
            (
                await self.db.execute(
                    select(CourseVersion).join(
                        latest,
                        (CourseVersion.course_id == latest.c.course_id)
                        & (CourseVersion.version_number == latest.c.number),
                    )
                )
            )
            .scalars()
            .all()
        )
        owned = set(
            (
                await self.db.execute(
                    select(Enrollment.version_id).where(Enrollment.learner_id == actor.id)
                )
            )
            .scalars()
            .all()
        )
        interests = {item.lower() for item in getattr(actor, "interests", None) or []}

        def score(version: CourseVersion) -> tuple[int, float]:
            tags = {tag.lower() for tag in version.tags}
            title_words = words(version.title or "")
            points = (
                2 * len(tags & interests) + len(tags & query_words) + len(title_words & query_words)
            )
            published = version.published_at.timestamp() if version.published_at else 0.0
            return points, published

        ranked = sorted(
            (version for version in versions if version.id not in owned), key=score, reverse=True
        )
        return ranked[:limit] if limit is not None else ranked

    async def recommendations(
        self, actor: ActorProtocol, *, params: PageParams
    ) -> PaginatedResponse[VersionSummary]:
        ensure_active_user(actor)
        ranked = await self._recommended(actor, set())
        page = ranked[params.offset : params.offset + params.page_size]
        return paginate(await self.courses.summaries(page, actor), total=len(ranked), params=params)
