from __future__ import annotations

import uuid
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from app.core.types import NonBlankStr, UTCDateTime
from app.modules.assessments.models import AssessmentType

SelectionMode = Literal["single", "multiple"]


# --------------------------------------------------------------------- requests


class OptionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: NonBlankStr = Field(min_length=1, max_length=1000)
    correct: bool = False


class QuestionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: NonBlankStr = Field(min_length=1, max_length=5000)
    points: float = Field(default=1, gt=0, le=1000)
    options: list[OptionInput] = Field(default_factory=list, max_length=10)


class CreateAssessmentRequest(BaseModel):
    """Type rules:
    - `mcq`: at least one question; each needs 2-10 options with at least one correct.
      Auto-graded (`graded` defaults to true); `review_required` must be false.
    - `practical`: no questions. A graded practical needs `review_required` (the tutor scores it).
    - `exercise`: no questions, not graded, no review, pass mark or attempt limit.
    `pass_mark` (0-100) needs `graded`. `deadline` must be in the future.
    """

    model_config = ConfigDict(extra="forbid")

    type: AssessmentType
    title: NonBlankStr = Field(min_length=1, max_length=200)
    instructions: str | None = Field(default=None, max_length=20_000)
    required: bool = True
    graded: bool | None = None
    review_required: bool = False
    notify_tutor: bool = False
    pass_mark: float | None = Field(default=None, ge=0, le=100)
    deadline: AwareDatetime | None = None
    max_attempts: int | None = Field(default=None, ge=1, le=100)
    questions: list[QuestionInput] = Field(default_factory=list, max_length=100)


class UpdateAssessmentRequest(BaseModel):
    """Partial update; the type cannot change. `questions`, when sent, replaces every question.

    Once any submission references the current revision, an edit creates a new revision and
    leaves the old one (and its grades) untouched.
    """

    model_config = ConfigDict(extra="forbid")

    title: NonBlankStr | None = Field(default=None, min_length=1, max_length=200)
    instructions: str | None = Field(default=None, max_length=20_000)
    required: bool | None = None
    graded: bool | None = None
    review_required: bool | None = None
    notify_tutor: bool | None = None
    pass_mark: float | None = Field(default=None, ge=0, le=100)
    deadline: AwareDatetime | None = None
    max_attempts: int | None = Field(default=None, ge=1, le=100)
    questions: list[QuestionInput] | None = Field(default=None, max_length=100)


# -------------------------------------------------------------------- responses


class OptionDTO(BaseModel):
    id: uuid.UUID
    text: str


class LearnerQuestion(BaseModel):
    """Question as a learner sees it: never includes which options are correct."""

    id: uuid.UUID
    text: str
    position: int
    points: float
    selection_mode: SelectionMode
    options: list[OptionDTO]


class Question(LearnerQuestion):
    """Staff view of a question, with the correct option IDs."""

    correct_option_ids: list[uuid.UUID]


class _AssessmentBase(BaseModel):
    id: uuid.UUID
    unit_id: uuid.UUID
    version_id: uuid.UUID
    revision_id: uuid.UUID
    type: AssessmentType
    title: str
    instructions: str | None
    required: bool
    graded: bool
    review_required: bool
    notify_tutor: bool
    pass_mark: float | None
    deadline: UTCDateTime | None
    max_attempts: int | None


class Assessment(_AssessmentBase):
    """Staff view (course staff only)."""

    revision_number: int
    questions: list[Question]
    submission_count: int
    created_at: UTCDateTime
    updated_at: UTCDateTime


class LearnerAssessment(_AssessmentBase):
    """Learner view: no correct answers, plus the learner's own standing.

    `best_score_percent` is the selected score (best graded attempt, MEMORY D1). `passed` is
    null without a pass mark or a score. `requirement_met` is false while this assessment still
    blocks completing its unit (MEMORY D2). A `locked` assessment carries no questions.
    """

    questions: list[LearnerQuestion]
    attempts_used: int
    attempts_remaining: int | None
    can_submit: bool
    allowed_mime_types: list[str]
    max_file_bytes: int | None
    best_score_percent: float | None
    passed: bool | None
    requirement_met: bool
    locked: bool = False
