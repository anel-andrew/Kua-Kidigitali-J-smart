from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict

from app.core.types import UTCDateTime


class Certificate(BaseModel):
    """Earned graduation certificate issued automatically at 100% course completion."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    certificate_code: str
    enrollment_id: uuid.UUID
    version_id: uuid.UUID
    learner_name: str
    course_title: str
    issued_at: UTCDateTime


class CertificateVerification(BaseModel):
    """Public verification response for a Certificate ID."""

    valid: bool = True
    certificate_code: str
    learner_name: str
    course_title: str
    issued_at: UTCDateTime
