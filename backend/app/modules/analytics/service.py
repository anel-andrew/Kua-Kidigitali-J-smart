"""BE-13 analytics. Scope is applied *before* aggregation: a tutor's numbers are computed only
from versions of courses they are assigned to; platform revenue is super-admin only. Every rate
is null when its denominator is zero."""

from __future__ import annotations

import uuid
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from fastapi import status
from sqlalchemy import Select, func, select, true
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError, ErrorCode
from app.core.pagination import PageParams, PaginatedResponse, paginate
from app.core.permissions import ActorProtocol, UserRole, ensure_roles
from app.database.base import utc_now
from app.modules.analytics.schemas import (
    AssessmentStats,
    LearnerDetail,
    Overview,
    QuestionStats,
    Revenue,
    RosterEntry,
    TrendPoint,
    VersionAnalytics,
    VersionRevenue,
)
from app.modules.assessments.models import Assessment, AssessmentRevision, Question
from app.modules.assessments.repository import assessments_in_units, current_revisions
from app.modules.auth.models import User
from app.modules.auth.schemas import User as UserDTO
from app.modules.content.models import Unit
from app.modules.content.schemas import Unit as UnitDTO
from app.modules.courses.access import ensure_course_staff, get_version_or_404
from app.modules.courses.models import Course, CourseTutor, CourseVersion
from app.modules.grading.models import Review, ReviewState
from app.modules.grading.policy import as_utc, grades_for_enrollments
from app.modules.payments.models import Payment, PaymentStatus
from app.modules.progress.models import Enrollment, EnrollmentStatus, UnitProgress
from app.modules.progress.service import enrollment_dtos, unit_states
from app.modules.submissions.models import Submission, SubmissionAnswer, SubmissionStatus
from app.modules.submissions.service import submission_dtos


def rate(numerator: int, denominator: int) -> float | None:
    if denominator == 0:
        return None
    return float((Decimal(numerator) * 100 / denominator).quantize(Decimal("0.01"), ROUND_HALF_UP))


def mean(values: list[Any]) -> float | None:
    if not values:
        return None
    total = sum((Decimal(str(value)) for value in values), Decimal(0))
    return float((total / len(values)).quantize(Decimal("0.01"), ROUND_HALF_UP))


class AnalyticsService:
    def __init__(self, db: AsyncSession, settings: Settings) -> None:
        self.db = db
        self.settings = settings

    async def _scoped_versions(self, actor: ActorProtocol) -> Select[Any] | None:
        """A subquery of version IDs in scope, or None for the whole platform (super admin)."""
        ensure_roles(actor, (UserRole.SUPER_ADMIN, UserRole.TUTOR))
        if actor.role == UserRole.SUPER_ADMIN:
            return None
        assigned = select(CourseTutor.course_id).where(CourseTutor.tutor_id == actor.id)
        return select(CourseVersion.id).where(CourseVersion.course_id.in_(assigned))

    def _window(self, start: datetime | None, end: datetime | None) -> tuple[datetime, datetime]:
        window_end = as_utc(end) if end else utc_now()
        window_start = (
            as_utc(start)
            if start
            else window_end - timedelta(days=self.settings.active_learner_days)
        )
        if window_start > window_end:
            raise AppError(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                code=ErrorCode.VALIDATION_ERROR,
                message="`from` must be before `to`.",
                field_errors={"from": "Must be before `to`."},
            )
        return window_start, window_end

    async def overview(
        self, actor: ActorProtocol, *, start: datetime | None, end: datetime | None
    ) -> Overview:
        scope = await self._scoped_versions(actor)
        window_start, window_end = self._window(start, end)
        filtered = start is not None or end is not None

        def in_scope(column: Any) -> Any:
            return true() if scope is None else column.in_(scope)

        enrollment_filter = [in_scope(Enrollment.version_id)]
        if filtered:
            enrollment_filter += [
                Enrollment.enrolled_at >= window_start,
                Enrollment.enrolled_at <= window_end,
            ]
        enrollments = list(
            (await self.db.execute(select(Enrollment).where(*enrollment_filter))).scalars().all()
        )
        completions = [item for item in enrollments if item.status == EnrollmentStatus.COMPLETED]

        learners = int(
            await self.db.scalar(
                select(func.count(func.distinct(Enrollment.learner_id))).where(
                    in_scope(Enrollment.version_id)
                )
            )
            or 0
        )

        if scope is None:
            courses = int(await self.db.scalar(select(func.count()).select_from(Course)) or 0)
            tutors = int(
                await self.db.scalar(
                    select(func.count())
                    .select_from(User)
                    .where(User.role == UserRole.TUTOR, User.active.is_(True))
                )
                or 0
            )
        else:
            course_ids = select(CourseTutor.course_id).where(CourseTutor.tutor_id == actor.id)
            courses = int(
                await self.db.scalar(
                    select(func.count(func.distinct(CourseTutor.course_id))).where(
                        CourseTutor.tutor_id == actor.id
                    )
                )
                or 0
            )
            tutors = int(
                await self.db.scalar(
                    select(func.count(func.distinct(CourseTutor.tutor_id))).where(
                        CourseTutor.course_id.in_(course_ids)
                    )
                )
                or 0
            )

        submission_version = (
            select(Submission.id)
            .join(Assessment, Assessment.id == Submission.assessment_id)
            .join(Unit, Unit.id == Assessment.unit_id)
            .where(in_scope(Unit.version_id))
        )
        active: set[uuid.UUID] = set()
        active.update(
            (
                await self.db.execute(
                    select(Enrollment.learner_id).where(
                        in_scope(Enrollment.version_id),
                        Enrollment.enrolled_at >= window_start,
                        Enrollment.enrolled_at <= window_end,
                    )
                )
            )
            .scalars()
            .all()
        )
        active.update(
            (
                await self.db.execute(
                    select(Enrollment.learner_id)
                    .join(UnitProgress, UnitProgress.enrollment_id == Enrollment.id)
                    .where(
                        in_scope(Enrollment.version_id),
                        UnitProgress.completed_at >= window_start,
                        UnitProgress.completed_at <= window_end,
                    )
                )
            )
            .scalars()
            .all()
        )
        active.update(
            (
                await self.db.execute(
                    select(Submission.learner_id).where(
                        Submission.id.in_(submission_version),
                        Submission.submitted_at >= window_start,
                        Submission.submitted_at <= window_end,
                    )
                )
            )
            .scalars()
            .all()
        )

        pending_submissions = int(
            await self.db.scalar(
                select(func.count())
                .select_from(Submission)
                .where(
                    Submission.id.in_(submission_version),
                    Submission.status == SubmissionStatus.AWAITING_REVIEW,
                )
            )
            or 0
        )
        pending_reviews = int(
            await self.db.scalar(
                select(func.count())
                .select_from(Review)
                .where(
                    Review.submission_id.in_(submission_version), Review.state == ReviewState.DRAFT
                )
            )
            or 0
        )
        graded_count = int(
            await self.db.scalar(
                select(func.count())
                .select_from(Submission)
                .join(AssessmentRevision, AssessmentRevision.id == Submission.revision_id)
                .where(
                    Submission.id.in_(submission_version),
                    Submission.status == SubmissionStatus.GRADED,
                    Submission.score_percent.is_not(None),
                    AssessmentRevision.graded.is_(True),
                )
            )
            or 0
        )
        grades = await grades_for_enrollments(self.db, [item.id for item in enrollments])

        days = Counter(
            as_utc(enrolled).date()
            for enrolled in (
                await self.db.execute(
                    select(Enrollment.enrolled_at).where(
                        in_scope(Enrollment.version_id),
                        Enrollment.enrolled_at >= window_start,
                        Enrollment.enrolled_at <= window_end,
                    )
                )
            )
            .scalars()
            .all()
        )
        trend = []
        day = window_start.date()
        while day <= window_end.date():
            trend.append(TrendPoint(date=day, enrollments=days.get(day, 0)))
            day += timedelta(days=1)

        return Overview(
            window_start=window_start,
            window_end=window_end,
            learners=learners,
            courses=courses,
            tutors=tutors,
            enrollments=len(enrollments),
            active_learners=len(active),
            completions=len(completions),
            completion_rate=rate(len(completions), len(enrollments)),
            pending_reviews=pending_reviews,
            pending_submissions=pending_submissions,
            graded_count=graded_count,
            average_grade=mean([value for value in grades.values() if value is not None]),
            trend=trend,
        )

    async def version_analytics(
        self, actor: ActorProtocol, version_id: uuid.UUID
    ) -> VersionAnalytics:
        version = await get_version_or_404(self.db, version_id)
        await ensure_course_staff(self.db, actor, version.course_id)
        enrollments = list(
            (await self.db.execute(select(Enrollment).where(Enrollment.version_id == version.id)))
            .scalars()
            .all()
        )
        completions = sum(1 for item in enrollments if item.status == EnrollmentStatus.COMPLETED)
        grades = await grades_for_enrollments(self.db, [item.id for item in enrollments])

        unit_ids = list(
            (await self.db.execute(select(Unit.id).where(Unit.version_id == version.id)))
            .scalars()
            .all()
        )
        assessments = await assessments_in_units(self.db, unit_ids)
        revisions = await current_revisions(self.db, [item.id for item in assessments])
        submissions = list(
            (
                await self.db.execute(
                    select(Submission, AssessmentRevision.graded)
                    .join(AssessmentRevision, AssessmentRevision.id == Submission.revision_id)
                    .where(Submission.assessment_id.in_([item.id for item in assessments]))
                )
            ).all()
        )
        by_assessment: dict[uuid.UUID, list[tuple[Submission, bool]]] = defaultdict(list)
        for submission, graded in submissions:
            by_assessment[submission.assessment_id].append((submission, graded))

        required = [item for item in assessments if revisions[item.id].required]
        submitted_pairs = {
            (submission.enrollment_id, submission.assessment_id)
            for submission, _graded in submissions
            if submission.status != SubmissionStatus.REVISION_REQUESTED
            and submission.assessment_id in {item.id for item in required}
        }
        graded_count = sum(
            1
            for submission, graded in submissions
            if graded
            and submission.status == SubmissionStatus.GRADED
            and submission.score_percent is not None
        )

        stats: list[AssessmentStats] = []
        for assessment in assessments:
            revision = revisions[assessment.id]
            best: dict[uuid.UUID, Decimal] = {}
            for submission, graded in by_assessment[assessment.id]:
                if (
                    graded
                    and submission.status == SubmissionStatus.GRADED
                    and submission.score_percent is not None
                ):
                    current = best.get(submission.learner_id)
                    if current is None or submission.score_percent > current:
                        best[submission.learner_id] = submission.score_percent
            pass_rate = None
            if revision.graded and revision.pass_mark is not None:
                passed = sum(1 for score in best.values() if score >= revision.pass_mark)
                pass_rate = rate(passed, len(best))
            stats.append(
                AssessmentStats(
                    assessment_id=assessment.id,
                    title=revision.title,
                    average_grade=mean(list(best.values())),
                    graded_count=len(best),
                    pass_rate=pass_rate,
                    questions=await self._question_stats(revision.id),
                )
            )

        return VersionAnalytics(
            enrollments=len(enrollments),
            completion_rate=rate(completions, len(enrollments)),
            submission_rate=rate(len(submitted_pairs), len(enrollments) * len(required)),
            average_grade=mean([value for value in grades.values() if value is not None]),
            graded_count=graded_count,
            assessments=stats,
        )

    async def _question_stats(self, revision_id: uuid.UUID) -> list[QuestionStats]:
        """Per-question correctness for one revision (answers on other revisions excluded)."""
        questions = list(
            (
                await self.db.execute(
                    select(Question)
                    .where(Question.revision_id == revision_id)
                    .order_by(Question.position)
                )
            )
            .scalars()
            .all()
        )
        result = []
        for question in questions:
            awarded = list(
                (
                    await self.db.execute(
                        select(SubmissionAnswer.points_awarded).where(
                            SubmissionAnswer.question_id == question.id
                        )
                    )
                )
                .scalars()
                .all()
            )
            correct = sum(1 for points in awarded if points >= question.points)
            result.append(
                QuestionStats(
                    question_id=question.id,
                    text=question.text,
                    answered_count=len(awarded),
                    correct_rate=rate(correct, len(awarded)),
                )
            )
        return result

    # ------------------------------------------------------------------ roster

    async def list_learners(
        self, actor: ActorProtocol, version_id: uuid.UUID, *, params: PageParams
    ) -> PaginatedResponse[RosterEntry]:
        """Learners enrolled in a version, newest enrolment first (course staff only)."""
        version = await get_version_or_404(self.db, version_id)
        await ensure_course_staff(self.db, actor, version.course_id)

        base = (
            select(Enrollment, User)
            .join(User, User.id == Enrollment.learner_id)
            .where(Enrollment.version_id == version_id)
        )
        total = int(await self.db.scalar(select(func.count()).select_from(base.subquery())) or 0)
        rows = (
            await self.db.execute(
                base.order_by(Enrollment.enrolled_at.desc(), Enrollment.id)
                .offset(params.offset)
                .limit(params.page_size)
            )
        ).all()
        enrollments = await enrollment_dtos(self.db, [row[0] for row in rows])
        items = [
            RosterEntry(user=UserDTO.model_validate(row[1]), enrollment=dto)
            for row, dto in zip(rows, enrollments, strict=True)
        ]
        return paginate(items, total=total, params=params)

    async def learner_detail(
        self, actor: ActorProtocol, version_id: uuid.UUID, learner_id: uuid.UUID
    ) -> LearnerDetail:
        """One learner's progress and attempts in a version (course staff only).

        A learner who is not enrolled in this version answers 404, the same as an unknown one,
        so staff of one course cannot probe for learners of another.
        """
        version = await get_version_or_404(self.db, version_id)
        await ensure_course_staff(self.db, actor, version.course_id)

        row = (
            await self.db.execute(
                select(Enrollment, User)
                .join(User, User.id == Enrollment.learner_id)
                .where(Enrollment.version_id == version_id, Enrollment.learner_id == learner_id)
            )
        ).one_or_none()
        if row is None:
            raise AppError(
                status_code=status.HTTP_404_NOT_FOUND,
                code=ErrorCode.NOT_FOUND,
                message="Learner not found in this version.",
            )
        enrollment, user = row[0], row[1]

        states = await unit_states(self.db, version_id, enrollment)
        submissions = (
            (
                await self.db.execute(
                    select(Submission)
                    .where(Submission.enrollment_id == enrollment.id)
                    .order_by(Submission.submitted_at.desc(), Submission.id)
                )
            )
            .scalars()
            .all()
        )
        return LearnerDetail(
            user=UserDTO.model_validate(user),
            enrollment=(await enrollment_dtos(self.db, [enrollment]))[0],
            units=[
                UnitDTO(
                    id=state.unit.id,
                    version_id=state.unit.version_id,
                    title=state.unit.title,
                    position=state.unit.position,
                    required=state.unit.required,
                    locked=state.locked,
                    completed=state.completed,
                )
                for state in states
            ],
            submissions=await submission_dtos(self.db, list(submissions)),
        )

    # ----------------------------------------------------------------- revenue

    async def revenue(
        self, actor: ActorProtocol, *, start: datetime | None, end: datetime | None
    ) -> Revenue:
        ensure_roles(actor, (UserRole.SUPER_ADMIN,))
        conditions: list[Any] = []
        if start is not None:
            conditions.append(Payment.created_at >= as_utc(start))
        if end is not None:
            conditions.append(Payment.created_at <= as_utc(end))
        payments = list((await self.db.execute(select(Payment).where(*conditions))).scalars().all())
        counts = Counter(payment.status for payment in payments)
        succeeded = [p for p in payments if p.status == PaymentStatus.SUCCEEDED]
        totals: dict[uuid.UUID, list[int]] = defaultdict(list)
        for payment in succeeded:
            totals[payment.version_id].append(payment.amount_tzs)
        titles = {}
        if totals:
            titles = dict(
                (
                    await self.db.execute(
                        select(CourseVersion.id, CourseVersion.title).where(
                            CourseVersion.id.in_(list(totals))
                        )
                    )
                ).all()
            )
        by_version = sorted(
            (
                VersionRevenue(
                    version_id=version_id,
                    title=titles.get(version_id),
                    revenue_tzs=sum(amounts),
                    payments=len(amounts),
                )
                for version_id, amounts in totals.items()
            ),
            key=lambda item: item.revenue_tzs,
            reverse=True,
        )
        return Revenue(
            revenue_tzs=sum(p.amount_tzs for p in succeeded),
            succeeded=counts[PaymentStatus.SUCCEEDED],
            pending=counts[PaymentStatus.PENDING],
            failed=counts[PaymentStatus.FAILED],
            cancelled=counts[PaymentStatus.CANCELLED],
            by_version=by_version,
        )
