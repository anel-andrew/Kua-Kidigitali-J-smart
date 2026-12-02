from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, UUIDPrimaryKeyMixin, utc_now
from app.database.types import enum_type


class KnowledgeStatus(StrEnum):
    PENDING = "pending"
    READY = "ready"
    FAILED = "failed"


class KnowledgeChunk(UUIDPrimaryKeyMixin, Base):
    """A searchable piece of one resource in one version (the per-version AI corpus).

    Embeddings are stored as a JSON float array. Retrieval filters rows by authorized
    versions and unlocked units in SQL first, then scores only those rows; at pilot scale this
    needs no vector extension (switch to pgvector when the host supports it, MEMORY D4).
    """

    __tablename__ = "knowledge_chunks"

    version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("course_versions.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    unit_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("units.id", ondelete="CASCADE"), index=True, nullable=False
    )
    resource_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("resources.id", ondelete="CASCADE"), index=True, nullable=True
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now(), nullable=False
    )


class KnowledgeIndex(Base):
    """Indexing state of one version's corpus."""

    __tablename__ = "knowledge_indexes"

    version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("course_versions.id", ondelete="RESTRICT"), primary_key=True
    )
    status: Mapped[KnowledgeStatus] = mapped_column(
        enum_type(KnowledgeStatus, "knowledge_status"), nullable=False
    )
    ready_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    indexed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
