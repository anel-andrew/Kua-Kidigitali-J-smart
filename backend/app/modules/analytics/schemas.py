from __future__ import annotations

import uuid
from datetime import date

from pydantic import BaseModel

from app.core.types import UTCDateTime
from app.modules.auth.schemas import User
from app.modules.content.schemas import Unit
from app.modules.progress.schemas import Enrollment
from app.modules.submissions.schemas import Submission


class RosterEntry(BaseModel):
    """One learner on a version's roster (course staff view)."""

    user: User
    enrollment: Enrollment


class LearnerDetail(BaseModel):
    """A learner's record in one version: unit lock and completion state as that learner sees
    it, and every attempt they made at the version's assessments, newest first."""

    user: User
    enrollment: Enrollment
    units: list[Unit]
    submissions: list[Submission]


class TrendPoint(BaseModel):
    date: date
    enrollments: int


class Overview(BaseModel):
    """Scoped dashboard (super admin: platform; tutor: assigned courses). Rates are percentages
    and null when their denominator is zero. `active_learners` counts learners with a learning
    action (enrolment, unit completion, submission) inside the window (MEMORY D7)."""

    window_start: UTCDateTime
    window_end: UTCDateTime
    learners: int
    courses: int
    tutors: int
    enrollments: int
    active_learners: int
    completions: int
    completion_rate: float | None
    pending_reviews: int
    pending_submissions: int
    graded_count: int
    average_grade: float | None
    trend: list[TrendPoint]


class QuestionStats(BaseModel):
    question_id: uuid.UUID
    text: str
    answered_count: int
    correct_rate: float | None


class AssessmentStats(BaseModel):
    assessment_id: uuid.UUID
    title: str
    average_grade: float | None
    graded_count: int
    pass_rate: float | None
    questions: list[QuestionStats]


class VersionAnalytics(BaseModel):
    enrollments: int
    completion_rate: float | None
    submission_rate: float | None
    average_grade: float | None
    graded_count: int
    assessments: list[AssessmentStats]


class VersionRevenue(BaseModel):
    version_id: uuid.UUID
    title: str | None
    revenue_tzs: int
    payments: int


class Revenue(BaseModel):
    revenue_tzs: int
    succeeded: int
    pending: int
    failed: int
    cancelled: int
    by_version: list[VersionRevenue]
