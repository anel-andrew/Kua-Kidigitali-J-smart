from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, StringArray, UUIDPrimaryKeyMixin, utc_now
from app.database.types import enum_type


class SubmissionStatus(StrEnum):
    SUBMITTED = "submitted"  # exercise completion
    AWAITING_REVIEW = "awaiting_review"
    GRADED = "graded"  # auto-scored MCQ, or a published review
    STORED_UNGRADED = "stored_ungraded"
    REVISION_REQUESTED = "revision_requested"


class Submission(UUIDPrimaryKeyMixin, Base):
    """One learner attempt at an assessment, tied to the revision it answered."""

    __tablename__ = "submissions"
    __table_args__ = (
        # Explicit names: the naming convention only uses the first column, so these would clash.
        UniqueConstraint(
            "assessment_id", "learner_id", "attempt", name="uq_submissions_learner_attempt"
        ),
        UniqueConstraint(
            "assessment_id",
            "learner_id",
            "idempotency_key",
            name="uq_submissions_learner_idempotency_key",
        ),
        CheckConstraint("attempt >= 1", name="attempt_positive"),
        CheckConstraint(
            "score_percent IS NULL OR (score_percent >= 0 AND score_percent <= 100)",
            name="score_percent_range",
        ),
    )

    assessment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("assessments.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    revision_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("assessment_revisions.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    learner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    enrollment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("enrollments.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    attempt: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[SubmissionStatus] = mapped_column(
        enum_type(SubmissionStatus, "submission_status"), index=True, nullable=False
    )
    score_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    # Published feedback only; review drafts live in `reviews`.
    feedback: Mapped[str | None] = mapped_column(Text, nullable=True)
    links: Mapped[list[str]] = mapped_column(StringArray, nullable=False, default=list)
    idempotency_key: Mapped[str | None] = mapped_column(String(100), nullable=True)
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        server_default=func.now(),
        index=True,
        nullable=False,
    )
    graded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SubmissionAnswer(Base):
    __tablename__ = "answers"

    submission_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("submissions.id", ondelete="RESTRICT"), primary_key=True
    )
    question_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("questions.id", ondelete="RESTRICT"), primary_key=True, index=True
    )
    selected_option_ids: Mapped[list[str]] = mapped_column(
        StringArray, nullable=False, default=list
    )
    points_awarded: Mapped[Decimal] = mapped_column(Numeric(7, 2), nullable=False)


class SubmissionFile(Base):
    __tablename__ = "submission_files"

    submission_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("submissions.id", ondelete="RESTRICT"), primary_key=True
    )
    file_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("files.id", ondelete="RESTRICT"), primary_key=True, index=True
    )
