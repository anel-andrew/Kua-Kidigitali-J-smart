from __future__ import annotations

import uuid

from pydantic import BaseModel

from app.core.types import UTCDateTime
from app.modules.progress.models import EnrollmentStatus


class Enrollment(BaseModel):
    """Shared API `Enrollment` DTO."""

    id: uuid.UUID
    version_id: uuid.UUID
    learner_id: uuid.UUID
    status: EnrollmentStatus
    progress_percent: float
    # Equal-weight mean of graded assessments; null until assessments exist (Slice 3).
    grade_percent: float | None = None
    enrolled_at: UTCDateTime
    completed_at: UTCDateTime | None = None


class UnitEntitlement(BaseModel):
    """Individually purchased module owned by a learner."""

    id: uuid.UUID
    version_id: uuid.UUID
    unit_id: uuid.UUID
    course_title: str | None = None
    unit_title: str
    granted_at: UTCDateTime
