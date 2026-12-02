from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict, Field

from app.core.types import UTCDateTime
from app.modules.assessments.schemas import Assessment, LearnerAssessment
from app.modules.grading.schemas import Review
from app.modules.progress.schemas import Enrollment
from app.modules.submissions.models import SubmissionStatus


class AnswerInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question_id: uuid.UUID
    option_ids: list[uuid.UUID] = Field(default_factory=list, max_length=10)


class CreateSubmissionRequest(BaseModel):
    """`revision_id` must be the assessment's current revision (else 409 `STALE_REVISION`).

    - `mcq`: `answers` only; an unanswered question scores zero.
    - `practical`: at least one of `file_ids` (ready `submission` files you uploaded) or
      `links` (https URLs).
    Exercises use `POST /assessments/{id}/complete` instead.
    """

    model_config = ConfigDict(extra="forbid")

    revision_id: uuid.UUID
    answers: list[AnswerInput] = Field(default_factory=list, max_length=100)
    file_ids: list[uuid.UUID] = Field(default_factory=list, max_length=10)
    links: list[str] = Field(default_factory=list, max_length=10)


class Answer(BaseModel):
    question_id: uuid.UUID
    option_ids: list[uuid.UUID]


class Submission(BaseModel):
    """Shared API `Submission` DTO. `feedback` and a reviewed `score_percent` appear only once
    the review is published."""

    id: uuid.UUID
    assessment_id: uuid.UUID
    revision_id: uuid.UUID
    learner_id: uuid.UUID
    attempt: int
    status: SubmissionStatus
    answers: list[Answer]
    file_ids: list[uuid.UUID]
    links: list[str]
    score_percent: float | None
    feedback: str | None
    submitted_at: UTCDateTime
    graded_at: UTCDateTime | None


class SubmissionDetail(BaseModel):
    """A submission with the revision it answered. `review` (including drafts) is staff-only
    and always null for the learner."""

    submission: Submission
    assessment: Assessment | LearnerAssessment
    review: Review | None


class ExerciseCompletion(BaseModel):
    assessment: LearnerAssessment
    submission: Submission
    enrollment: Enrollment


class MyAssessment(BaseModel):
    """Entry of `GET /me/assessments`. A locked assessment carries no questions."""

    assessment: LearnerAssessment
    version_id: uuid.UUID
    latest_submission: Submission | None
    locked: bool
