from __future__ import annotations

import secrets
import uuid

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, ErrorCode
from app.core.pagination import PageParams, PaginatedResponse, paginate
from app.core.permissions import ActorProtocol, UserRole, ensure_active_user
from app.database.base import utc_now
from app.modules.auth.models import User as UserModel
from app.modules.certificates.models import Certificate
from app.modules.certificates.pdf import render_certificate_pdf
from app.modules.certificates.schemas import Certificate as CertificateDTO
from app.modules.certificates.schemas import CertificateVerification
from app.modules.courses.access import is_course_staff
from app.modules.courses.models import CourseVersion
from app.modules.progress.models import Enrollment


def _generate_code() -> str:
    year = utc_now().year
    token = secrets.token_hex(4).upper()
    return f"KK-{year}-{token}"


async def issue_certificate_for_enrollment(db: AsyncSession, enrollment: Enrollment) -> Certificate:
    """Idempotently issue a graduation certificate when an enrollment reaches 100% completion."""
    existing = (
        await db.execute(select(Certificate).where(Certificate.enrollment_id == enrollment.id))
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    learner = await db.get(UserModel, enrollment.learner_id)
    version = await db.get(CourseVersion, enrollment.version_id)
    cert = Certificate(
        certificate_code=_generate_code(),
        enrollment_id=enrollment.id,
        learner_id=enrollment.learner_id,
        version_id=enrollment.version_id,
        learner_name=learner.name if learner else "Mwanafunzi",
        course_title=(version.title if version and version.title else "Kozi ya Kua Kidijitali"),
        issued_at=enrollment.completed_at or utc_now(),
    )
    db.add(cert)
    await db.flush()
    return cert


class CertificateService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def list_mine(
        self, actor: ActorProtocol, *, params: PageParams
    ) -> PaginatedResponse[CertificateDTO]:
        ensure_active_user(actor)
        base = select(Certificate).where(Certificate.learner_id == actor.id)
        total = int(await self.db.scalar(select(func.count()).select_from(base.subquery())) or 0)
        rows = (
            (
                await self.db.execute(
                    base.order_by(Certificate.issued_at.desc(), Certificate.id)
                    .offset(params.offset)
                    .limit(params.page_size)
                )
            )
            .scalars()
            .all()
        )
        return paginate(
            [CertificateDTO.model_validate(row) for row in rows], total=total, params=params
        )

    async def download_pdf(
        self, actor: ActorProtocol, certificate_id: uuid.UUID
    ) -> tuple[Certificate, bytes]:
        ensure_active_user(actor)
        cert = await self.db.get(Certificate, certificate_id)
        if cert is None:
            raise AppError(
                status_code=status.HTTP_404_NOT_FOUND,
                code=ErrorCode.NOT_FOUND,
                message="Certificate not found.",
            )
        allowed = cert.learner_id == actor.id or actor.role == UserRole.SUPER_ADMIN
        if not allowed:
            version = await self.db.get(CourseVersion, cert.version_id)
            if version is not None:
                allowed = await is_course_staff(self.db, actor, version.course_id)
        if not allowed:
            raise AppError(
                status_code=status.HTTP_404_NOT_FOUND,
                code=ErrorCode.NOT_FOUND,
                message="Certificate not found.",
            )
        return cert, render_certificate_pdf(cert)

    async def verify(self, certificate_code: str) -> CertificateVerification:
        normalized = certificate_code.strip().upper()
        cert = (
            await self.db.execute(
                select(Certificate).where(Certificate.certificate_code == normalized)
            )
        ).scalar_one_or_none()
        if cert is None:
            raise AppError(
                status_code=status.HTTP_404_NOT_FOUND,
                code=ErrorCode.NOT_FOUND,
                message="Certificate not found.",
            )
        return CertificateVerification(
            valid=True,
            certificate_code=cert.certificate_code,
            learner_name=cert.learner_name,
            course_title=cert.course_title,
            issued_at=cert.issued_at,
        )
