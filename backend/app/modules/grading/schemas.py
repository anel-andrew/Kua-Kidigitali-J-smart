from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.types import UTCDateTime
from app.modules.grading.models import ReviewState
from app.modules.submissions.models import SubmissionStatus


class ReviewRequest(BaseModel):
    """`draft` saves privately; `publish` releases score and feedback to the learner;
    `request_revision` returns the work with feedback (it does not use up an attempt).

    A graded assessment needs `score_percent` to publish; an ungraded one takes none.
    """

    model_config = ConfigDict(extra="forbid")

    action: Literal["draft", "publish", "request_revision"]
    score_percent: float | None = Field(default=None, ge=0, le=100)
    feedback: str | None = Field(default=None, max_length=20_000)


class Review(BaseModel):
    """Staff-only view of a submission's review, including an unpublished draft."""

    id: uuid.UUID
    submission_id: uuid.UUID
    tutor_id: uuid.UUID
    state: ReviewState
    score_percent: float | None
    feedback: str | None
    published_at: UTCDateTime | None
    updated_at: UTCDateTime


class GradeItem(BaseModel):
    assessment_id: uuid.UUID
    title: str
    required: bool
    # Selected score (best graded attempt); null when none yet.
    score_percent: float | None
    # Status of the latest attempt, or null if never attempted.
    status: SubmissionStatus | None
    pending: bool
    passed: bool | None


class GradeEntry(BaseModel):
    """One enrollment's gradebook row. `grade_percent` is the equal-weight mean of the selected
    scores of graded assessments (null when none); pending items are counted separately."""

    enrollment_id: uuid.UUID
    version_id: uuid.UUID
    grade_percent: float | None
    pending_count: int
    assessments: list[GradeItem]
