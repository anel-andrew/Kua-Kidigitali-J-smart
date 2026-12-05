from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, UUIDPrimaryKeyMixin, utc_now


class Certificate(UUIDPrimaryKeyMixin, Base):
    """Issued automatically when a learner reaches 100% completion on a full-course enrollment.

    Snapshots `learner_name` and `course_title` at graduation so later edits never alter
    historical certificates.
    """

    __tablename__ = "certificates"

    certificate_code: Mapped[str] = mapped_column(
        String(40), unique=True, index=True, nullable=False
    )
    enrollment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("enrollments.id", ondelete="RESTRICT"), unique=True, index=True, nullable=False
    )
    learner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("course_versions.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    learner_name: Mapped[str] = mapped_column(String(200), nullable=False)
    course_title: Mapped[str] = mapped_column(String(200), nullable=False)
    issued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now(), nullable=False
    )
