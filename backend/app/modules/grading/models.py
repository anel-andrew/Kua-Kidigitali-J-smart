from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Numeric, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.database.types import enum_type


class ReviewState(StrEnum):
    DRAFT = "draft"
    PUBLISHED = "published"
    REVISION_REQUESTED = "revision_requested"


class Review(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A tutor's review of one submission. Drafts are never shown to the learner."""

    __tablename__ = "reviews"
    __table_args__ = (
        CheckConstraint(
            "score_percent IS NULL OR (score_percent >= 0 AND score_percent <= 100)",
            name="score_percent_range",
        ),
    )

    submission_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("submissions.id", ondelete="RESTRICT"), unique=True, nullable=False
    )
    tutor_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    score_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    feedback: Mapped[str | None] = mapped_column(Text, nullable=True)
    state: Mapped[ReviewState] = mapped_column(
        enum_type(ReviewState, "review_state"), index=True, nullable=False
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
