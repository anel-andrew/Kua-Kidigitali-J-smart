"""Shared course-scope checks used by the courses, content, files and progress modules."""

from __future__ import annotations

import uuid

from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, ErrorCode
from app.core.permissions import ActorProtocol, UserRole, ensure_active_user
from app.modules.courses.models import Course, CourseTutor, CourseVersion, VersionStatus
from app.modules.progress.models import Enrollment


def _not_found(message: str) -> AppError:
    return AppError(
        status_code=status.HTTP_404_NOT_FOUND, code=ErrorCode.NOT_FOUND, message=message
    )


async def get_course_or_404(db: AsyncSession, course_id: uuid.UUID) -> Course:
    course = await db.get(Course, course_id)
    if course is None:
        raise _not_found("Course not found.")
    return course


async def get_version_or_404(db: AsyncSession, version_id: uuid.UUID) -> CourseVersion:
    version = await db.get(CourseVersion, version_id)
    if version is None:
        raise _not_found("Course version not found.")
    return version


async def assigned_tutor_ids(db: AsyncSession, course_id: uuid.UUID) -> set[uuid.UUID]:
    result = await db.execute(
        select(CourseTutor.tutor_id).where(CourseTutor.course_id == course_id)
    )
    return set(result.scalars().all())


async def is_course_staff(
    db: AsyncSession, actor: ActorProtocol | None, course_id: uuid.UUID
) -> bool:
    """True for an active super_admin, or an active tutor assigned to the course."""
    if actor is None or not actor.active:
        return False
    if actor.role == UserRole.SUPER_ADMIN:
        return True
    if actor.role == UserRole.TUTOR:
        return actor.id in await assigned_tutor_ids(db, course_id)
    return False


async def ensure_course_staff(db: AsyncSession, actor: ActorProtocol, course_id: uuid.UUID) -> None:
    ensure_active_user(actor)
    if not await is_course_staff(db, actor, course_id):
        raise AppError(
            status_code=status.HTTP_403_FORBIDDEN,
            code=ErrorCode.FORBIDDEN,
            message="You are not assigned to this course.",
        )


async def get_enrollment(
    db: AsyncSession, version_id: uuid.UUID, actor: ActorProtocol | None
) -> Enrollment | None:
    if actor is None or actor.role != UserRole.LEARNER:
        return None
    result = await db.execute(
        select(Enrollment).where(
            Enrollment.version_id == version_id, Enrollment.learner_id == actor.id
        )
    )
    return result.scalar_one_or_none()


async def ensure_version_visible(
    db: AsyncSession, actor: ActorProtocol | None, version: CourseVersion
) -> None:
    """Course staff see every version; others see published versions or ones they own.

    Hidden versions answer 404 (not 403) so drafts do not leak.
    """
    if actor is not None:
        ensure_active_user(actor)
    if await is_course_staff(db, actor, version.course_id):
        return
    if version.status == VersionStatus.PUBLISHED:
        return
    if await get_enrollment(db, version.id, actor) is not None:
        return
    raise _not_found("Course version not found.")


def ensure_version_editable(version: CourseVersion) -> None:
    if version.status == VersionStatus.ARCHIVED:
        raise AppError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code=ErrorCode.INVALID_OPERATION,
            message="Archived versions cannot be modified.",
        )
