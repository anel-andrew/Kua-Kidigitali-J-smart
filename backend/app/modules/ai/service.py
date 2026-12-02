"""BE-10 AI tutor and BE-12 recommendations.

Security (CLAUDE.md rule 6): the set of versions and unlocked units a learner may read is
computed on the server and applied in SQL *before* any text reaches a provider. The question
itself never widens that set, so prompt injection cannot reach other content. Locked or
unowned courses are recommended from public catalogue metadata only.
"""

from __future__ import annotations

import math
import re
import uuid
from collections.abc import Sequence
from dataclasses import dataclass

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
    EmbeddingProvider,
    Passage,
)
from app.integrations.storage.local import ObjectStorage
from app.modules.ai.models import KnowledgeChunk, KnowledgeIndex, KnowledgeStatus
from app.modules.ai.schemas import (
    Chat,
    ChatRecommendation,
    ChatRequest,
    ChatSource,
    KnowledgeStatusResponse,
    ReindexResponse,
)
from app.modules.content.models import Resource, ResourceType, Unit
from app.modules.courses.access import ensure_course_staff, get_version_or_404
from app.modules.courses.models import CourseVersion, VersionStatus
from app.modules.courses.schemas import VersionSummary
from app.modules.courses.service import CourseService
from app.modules.progress.models import Enrollment
from app.modules.progress.service import unit_states

NO_MATERIAL = (
    "Samahani, sijapata jibu la swali hili katika masomo yako. Jaribu kuuliza kwa namna "
    "nyingine, au angalia kozi zinazopendekezwa."
)
REFUSED = "Samahani, siwezi kujibu swali hili."
_CHUNK_CHARS = 1200
_WORD = re.compile(r"\w+", re.UNICODE)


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
            if resource.type == ResourceType.TEXT and resource.text:
                body = resource.text
            elif resource.transcript:
                body = resource.transcript
            else:
                skipped += 1  # PDFs and videos without transcripts are not indexed yet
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
            if version_id is not None and not enrollments:
                raise AppError(
                    status_code=status.HTTP_403_FORBIDDEN,
                    code=ErrorCode.FORBIDDEN,
                    message="Enrol in this course to ask about it.",
                )
            scope: dict[uuid.UUID, set[uuid.UUID]] = {}
            for enrollment in enrollments:
                states = await unit_states(self.db, enrollment.version_id, enrollment)
                scope[enrollment.version_id] = {s.unit.id for s in states if not s.locked}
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

    async def chat(self, actor: ActorProtocol, data: ChatRequest) -> Chat:
        ensure_active_user(actor)
        scope = await self._scope(actor, data.version_id)
        candidates = await self._candidates(scope)
        recommendations = [
            ChatRecommendation(version_id=item.id, title=item.title, price_tzs=item.price_tzs)
            for item in await self._recommended(actor, words(data.message), limit=3)
        ]
        if not candidates:
            return Chat(
                id=uuid.uuid4(), answer=NO_MATERIAL, sources=[], recommendations=recommendations
            )

        try:
            [query_vector] = await self.embeddings.embed([data.message], input_type="query")
            ranked = sorted(
                ((cosine(query_vector, chunk.embedding), chunk) for chunk in candidates),
                key=lambda item: item[0],
                reverse=True,
            )
            chosen = [
                chunk
                for score, chunk in ranked[: self.settings.ai_top_k]
                if score >= self.settings.ai_min_similarity
            ]
            if not chosen:
                return Chat(
                    id=uuid.uuid4(), answer=NO_MATERIAL, sources=[], recommendations=recommendations
                )
            reply = await self.tutor.answer(
                question=data.message,
                passages=[Passage(title=chunk.title, text=chunk.text) for chunk in chosen],
            )
        except AIUnavailableError as exc:
            raise AppError(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                code=ErrorCode.PROVIDER_UNAVAILABLE,
                message="The AI tutor is unavailable right now. Please try again later.",
            ) from exc

        if reply.refused or not reply.text:
            text = REFUSED if reply.refused else NO_MATERIAL
            return Chat(id=uuid.uuid4(), answer=text, sources=[], recommendations=recommendations)
        cited = [chosen[i] for i in sorted(reply.cited) if 0 <= i < len(chosen)] or chosen
        sources: dict[tuple[uuid.UUID, uuid.UUID | None], ChatSource] = {}
        for chunk in cited:
            sources.setdefault(
                (chunk.unit_id, chunk.resource_id),
                ChatSource(
                    version_id=chunk.version_id,
                    unit_id=chunk.unit_id,
                    resource_id=chunk.resource_id,
                    title=chunk.title,
                ),
            )
        return Chat(
            id=uuid.uuid4(),
            answer=reply.text,
            sources=list(sources.values()),
            recommendations=recommendations,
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
