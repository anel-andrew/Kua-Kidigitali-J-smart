from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, ErrorCode
from app.core.pagination import PageParams, PaginatedResponse, paginate
from app.core.permissions import ActorProtocol, UserRole, ensure_active_user, ensure_roles
from app.database.base import utc_now
from app.modules.content.models import Unit
from app.modules.courses.access import (
    ensure_version_visible,
    get_enrollment,
    get_version_or_404,
    is_course_staff,
)
from app.modules.courses.models import AccessType, CourseVersion, VersionStatus
from app.modules.grading.policy import grades_for_enrollments, unmet_required_assessments
from app.modules.progress.models import Enrollment, EnrollmentStatus, UnitProgress
from app.modules.progress.schemas import Enrollment as EnrollmentDTO


async def _find_enrollment(
    db: AsyncSession, version_id: uuid.UUID, learner_id: uuid.UUID
) -> Enrollment | None:
    result = await db.execute(
        select(Enrollment).where(
            Enrollment.version_id == version_id, Enrollment.learner_id == learner_id
        )
    )
    return result.scalar_one_or_none()


@dataclass(slots=True)
class UnitState:
    unit: Unit
    locked: bool
    completed: bool


async def load_units(db: AsyncSession, version_id: uuid.UUID) -> list[Unit]:
    result = await db.execute(
        select(Unit).where(Unit.version_id == version_id).order_by(Unit.position)
    )
    return list(result.scalars().all())


async def unit_states(
    db: AsyncSession, version_id: uuid.UUID, enrollment: Enrollment | None
) -> list[UnitState]:
    """Lock and completion state for each unit, in order.

    A unit is locked until every *required* unit before it is complete; optional units never
    block. Without an enrollment (staff view) nothing is locked or completed.
    """
    units = await load_units(db, version_id)
    if enrollment is None:
        return [UnitState(unit=unit, locked=False, completed=False) for unit in units]

    done = set(
        (
            await db.execute(
                select(UnitProgress.unit_id).where(UnitProgress.enrollment_id == enrollment.id)
            )
        )
        .scalars()
        .all()
    )
    states: list[UnitState] = []
    blocked = False
    for unit in units:
        completed = unit.id in done
        states.append(UnitState(unit=unit, locked=blocked, completed=completed))
        if unit.required and not completed:
            blocked = True
    return states


async def ensure_unit_content_access(
    db: AsyncSession, actor: ActorProtocol | None, unit: Unit, version: CourseVersion
) -> None:
    """Course staff, or an enrolled learner whose unit is unlocked (entitlement + sequence)."""
    if await is_course_staff(db, actor, version.course_id):
        return
    await ensure_version_visible(db, actor, version)
    enrollment = await get_enrollment(db, version.id, actor)
    if enrollment is None:
        raise AppError(
            status_code=status.HTTP_403_FORBIDDEN,
            code=ErrorCode.FORBIDDEN,
            message="Enrol in this course to access its content.",
        )
    states = await unit_states(db, version.id, enrollment)
    state = next((item for item in states if item.unit.id == unit.id), None)
    if state is None or state.locked:
        raise AppError(
            status_code=status.HTTP_403_FORBIDDEN,
            code=ErrorCode.UNIT_LOCKED,
            message="This unit is locked until previous required units are completed.",
        )


def _progress_percent(units: Sequence[tuple[uuid.UUID, bool]], done: set[uuid.UUID]) -> float:
    """Share of required units completed (all units if none are required)."""
    basis = [unit_id for unit_id, required in units if required] or [
        unit_id for unit_id, _ in units
    ]
    if not basis:
        return 0.0
    completed = sum(1 for unit_id in basis if unit_id in done)
    return round(100 * completed / len(basis), 2)


async def enrollment_dtos(
    db: AsyncSession, enrollments: Sequence[Enrollment]
) -> list[EnrollmentDTO]:
    if not enrollments:
        return []
    version_ids = {item.version_id for item in enrollments}
    unit_rows = await db.execute(
        select(Unit.version_id, Unit.id, Unit.required)
        .where(Unit.version_id.in_(version_ids))
        .order_by(Unit.position)
    )
    units_by_version: dict[uuid.UUID, list[tuple[uuid.UUID, bool]]] = defaultdict(list)
    for version_id, unit_id, required in unit_rows.all():
        units_by_version[version_id].append((unit_id, required))

    progress_rows = await db.execute(
        select(UnitProgress.enrollment_id, UnitProgress.unit_id).where(
            UnitProgress.enrollment_id.in_([item.id for item in enrollments])
        )
    )
    done_by_enrollment: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    for enrollment_id, unit_id in progress_rows.all():
        done_by_enrollment[enrollment_id].add(unit_id)

    grades = await grades_for_enrollments(db, [item.id for item in enrollments])
    return [
        EnrollmentDTO(
            id=item.id,
            version_id=item.version_id,
            learner_id=item.learner_id,
            status=item.status,
            progress_percent=_progress_percent(
                units_by_version[item.version_id], done_by_enrollment[item.id]
            ),
            grade_percent=grades.get(item.id),
            enrolled_at=item.enrolled_at,
            completed_at=item.completed_at,
        )
        for item in enrollments
    ]


class ProgressService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def enroll_free(
        self, actor: ActorProtocol, version_id: uuid.UUID
    ) -> tuple[EnrollmentDTO, bool]:
        """Enrol a learner in a free published version. Idempotent: returns (dto, created)."""
        ensure_roles(actor, (UserRole.LEARNER,))
        version = await get_version_or_404(self.db, version_id)
        await ensure_version_visible(self.db, actor, version)

        existing = await get_enrollment(self.db, version.id, actor)
        if existing is not None:
            return (await enrollment_dtos(self.db, [existing]))[0], False

        if version.status != VersionStatus.PUBLISHED:
            raise AppError(
                status_code=status.HTTP_400_BAD_REQUEST,
                code=ErrorCode.INVALID_OPERATION,
                message="This version is no longer open for enrolment.",
            )
        if version.access_type != AccessType.FREE:
            raise AppError(
                status_code=status.HTTP_400_BAD_REQUEST,
                code=ErrorCode.PAYMENT_REQUIRED,
                message="This version requires a verified payment before enrolment.",
            )

        learner_id = actor.id
        enrollment = Enrollment(version_id=version.id, learner_id=learner_id)
        self.db.add(enrollment)
        try:
            await self.db.flush()
        except IntegrityError:
            # A concurrent request enrolled first; return that enrollment. The rollback expires
            # every ORM object (including `actor`), so only plain values are used after it.
            await self.db.rollback()
            existing = await _find_enrollment(self.db, version_id, learner_id)
            if existing is None:
                raise
            return (await enrollment_dtos(self.db, [existing]))[0], False
        return (await enrollment_dtos(self.db, [enrollment]))[0], True

    async def list_my_enrollments(
        self, actor: ActorProtocol, *, params: PageParams
    ) -> PaginatedResponse[EnrollmentDTO]:
        ensure_active_user(actor)
        base = select(Enrollment).where(Enrollment.learner_id == actor.id)
        total = int(await self.db.scalar(select(func.count()).select_from(base.subquery())) or 0)
        rows = await self.db.execute(
            base.order_by(Enrollment.enrolled_at.desc(), Enrollment.id)
            .offset(params.offset)
            .limit(params.page_size)
        )
        items = await enrollment_dtos(self.db, list(rows.scalars().all()))
        return paginate(items, total=total, params=params)

    async def complete_unit(self, actor: ActorProtocol, unit_id: uuid.UUID) -> EnrollmentDTO:
        """Mark a unit complete for the learner and update enrollment completion.

        Every required assessment in the unit must be met first (pass-to-progress, MEMORY D2).
        """
        ensure_roles(actor, (UserRole.LEARNER,))
        unit = await self.db.get(Unit, unit_id)
        if unit is None:
            raise AppError(
                status_code=status.HTTP_404_NOT_FOUND,
                code=ErrorCode.NOT_FOUND,
                message="Unit not found.",
            )
        version = await get_version_or_404(self.db, unit.version_id)
        await ensure_unit_content_access(self.db, actor, unit, version)
        enrollment = await get_enrollment(self.db, version.id, actor)
        assert enrollment is not None  # guaranteed by ensure_unit_content_access

        states = await unit_states(self.db, version.id, enrollment)
        state = next(item for item in states if item.unit.id == unit.id)
        if not state.completed:
            unmet = await unmet_required_assessments(self.db, actor.id, unit.id)
            if unmet:
                raise AppError(
                    status_code=status.HTTP_409_CONFLICT,
                    code=ErrorCode.ASSESSMENTS_INCOMPLETE,
                    message="Complete this unit's required assessments first.",
                    field_errors={"assessment_ids": ",".join(str(item) for item in unmet)},
                )
            version_id, learner_id = version.id, actor.id
            self.db.add(UnitProgress(enrollment_id=enrollment.id, unit_id=unit.id))
            try:
                await self.db.flush()
            except IntegrityError:
                # Completed concurrently; the row already exists. Use plain values only: the
                # rollback expired every ORM object.
                await self.db.rollback()
                found = await _find_enrollment(self.db, version_id, learner_id)
                assert found is not None
                enrollment = found

        if enrollment.status == EnrollmentStatus.ACTIVE:
            states = await unit_states(self.db, enrollment.version_id, enrollment)
            if all(item.completed for item in states if item.unit.required):
                # Completion is permanent: later edits to the version never revert it.
                enrollment.status = EnrollmentStatus.COMPLETED
                enrollment.completed_at = utc_now()
                await self.db.flush()

        return (await enrollment_dtos(self.db, [enrollment]))[0]
