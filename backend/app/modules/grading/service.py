from __future__ import annotations

import uuid

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, ErrorCode
from app.core.pagination import PageParams, PaginatedResponse, paginate
from app.core.permissions import ActorProtocol, UserRole, ensure_roles
from app.database.base import utc_now
from app.modules.assessments.models import Assessment, AssessmentRevision, AssessmentType
from app.modules.assessments.repository import assessments_in_units
from app.modules.assessments.service import to_decimal, to_float
from app.modules.content.models import Unit
from app.modules.courses.access import ensure_course_staff, get_version_or_404
from app.modules.courses.models import CourseTutor, CourseVersion
from app.modules.grading.models import Review, ReviewState
from app.modules.grading.policy import grades_for_enrollments, outcomes_for
from app.modules.grading.schemas import GradeEntry, GradeItem, ReviewRequest
from app.modules.notifications.models import NotificationType
from app.modules.notifications.service import enqueue_notice
from app.modules.progress.models import Enrollment
from app.modules.submissions.models import Submission, SubmissionStatus
from app.modules.submissions.schemas import Submission as SubmissionDTO
from app.modules.submissions.service import paged_submissions, submission_dtos

_REVIEWABLE = frozenset({SubmissionStatus.AWAITING_REVIEW, SubmissionStatus.STORED_UNGRADED})


def _invalid(field: str, message: str) -> AppError:
    return AppError(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        code=ErrorCode.VALIDATION_ERROR,
        message=message,
        field_errors={field: message},
    )


def _conflict(message: str) -> AppError:
    return AppError(status_code=status.HTTP_409_CONFLICT, code=ErrorCode.CONFLICT, message=message)


class GradingService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def review(
        self, actor: ActorProtocol, submission_id: uuid.UUID, data: ReviewRequest
    ) -> SubmissionDTO:
        """Save a private draft, publish score and feedback, or request a revision.

        Publishing and its notification happen in one transaction; publishing again updates the
        result but never sends a second notification."""
        submission = (
            await self.db.execute(
                select(Submission).where(Submission.id == submission_id).with_for_update()
            )
        ).scalar_one_or_none()
        if submission is None:
            raise AppError(
                status_code=status.HTTP_404_NOT_FOUND,
                code=ErrorCode.NOT_FOUND,
                message="Submission not found.",
            )
        assessment = await self.db.get(Assessment, submission.assessment_id)
        assert assessment is not None
        unit = await self.db.get(Unit, assessment.unit_id)
        assert unit is not None
        version = await get_version_or_404(self.db, unit.version_id)
        await ensure_course_staff(self.db, actor, version.course_id)

        revision = await self.db.get(AssessmentRevision, submission.revision_id)
        assert revision is not None
        if revision.type != AssessmentType.PRACTICAL:
            raise AppError(
                status_code=status.HTTP_400_BAD_REQUEST,
                code=ErrorCode.INVALID_OPERATION,
                message="Only practical submissions are reviewed.",
            )
        if submission.status == SubmissionStatus.REVISION_REQUESTED:
            raise _conflict("A revision was requested; review the learner's next attempt.")
        if submission.status == SubmissionStatus.GRADED and data.action != "publish":
            raise _conflict("This review is published; it can only be re-published.")
        if submission.status not in _REVIEWABLE | {SubmissionStatus.GRADED}:
            raise _conflict("This submission cannot be reviewed.")

        feedback = data.feedback.strip() if data.feedback and data.feedback.strip() else None
        if not revision.graded and data.score_percent is not None:
            raise _invalid("score_percent", "This assessment is not graded; leave the score empty.")
        if data.action == "publish" and revision.graded and data.score_percent is None:
            raise _invalid("score_percent", "A score is required to publish a graded review.")
        if data.action == "request_revision":
            if feedback is None:
                raise _invalid("feedback", "Explain what the learner should revise.")
            if data.score_percent is not None:
                raise _invalid("score_percent", "A revision request carries no score.")

        review = (
            await self.db.execute(select(Review).where(Review.submission_id == submission.id))
        ).scalar_one_or_none()
        if review is None:
            review = Review(submission_id=submission.id, tutor_id=actor.id, state=ReviewState.DRAFT)
            self.db.add(review)
        review.tutor_id = actor.id
        review.score_percent = to_decimal(data.score_percent)
        review.feedback = feedback

        now = utc_now()
        target = f"/submissions/{submission.id}"
        if data.action == "draft":
            review.state = ReviewState.DRAFT
        elif data.action == "publish":
            review.state = ReviewState.PUBLISHED
            review.published_at = now
            submission.status = SubmissionStatus.GRADED
            submission.score_percent = review.score_percent
            submission.feedback = feedback
            submission.graded_at = now
            await enqueue_notice(
                self.db,
                user_id=submission.learner_id,
                type=NotificationType.FEEDBACK_PUBLISHED,
                title="Maoni ya kazi yako yametolewa",
                message=f'Mkufunzi amekagua kazi yako ya "{revision.title}".',
                target_path=target,
                dedupe_key=f"review:{submission.id}:published",
            )
        else:
            review.state = ReviewState.REVISION_REQUESTED
            review.published_at = now
            submission.status = SubmissionStatus.REVISION_REQUESTED
            submission.score_percent = None
            submission.feedback = feedback
            await enqueue_notice(
                self.db,
                user_id=submission.learner_id,
                type=NotificationType.REVISION_REQUESTED,
                title="Kazi yako inahitaji marekebisho",
                message=f'Mkufunzi ameomba urekebishe kazi yako ya "{revision.title}".',
                target_path=target,
                dedupe_key=f"review:{submission.id}:revision",
            )
        await self.db.flush()
        return (await submission_dtos(self.db, [submission]))[0]

    async def review_queue(
        self,
        actor: ActorProtocol,
        *,
        params: PageParams,
        version_id: uuid.UUID | None = None,
        status_filter: SubmissionStatus | None = None,
    ) -> PaginatedResponse[SubmissionDTO]:
        """Submissions to review, oldest first. Tutors see only their assigned courses."""
        ensure_roles(actor, (UserRole.SUPER_ADMIN, UserRole.TUTOR))
        base = (
            select(Submission)
            .join(Assessment, Assessment.id == Submission.assessment_id)
            .join(Unit, Unit.id == Assessment.unit_id)
            .join(CourseVersion, CourseVersion.id == Unit.version_id)
            .where(Submission.status == (status_filter or SubmissionStatus.AWAITING_REVIEW))
        )
        if actor.role == UserRole.TUTOR:
            assigned = select(CourseTutor.course_id).where(CourseTutor.tutor_id == actor.id)
            base = base.where(CourseVersion.course_id.in_(assigned))
        if version_id is not None:
            version = await get_version_or_404(self.db, version_id)
            await ensure_course_staff(self.db, actor, version.course_id)
            base = base.where(CourseVersion.id == version.id)
        return await paged_submissions(self.db, base, params, oldest_first=True)

    async def my_grades(
        self, actor: ActorProtocol, *, params: PageParams
    ) -> PaginatedResponse[GradeEntry]:
        ensure_roles(actor, (UserRole.LEARNER,))
        base = select(Enrollment).where(Enrollment.learner_id == actor.id)
        total = int(await self.db.scalar(select(func.count()).select_from(base.subquery())) or 0)
        enrollments = (
            (
                await self.db.execute(
                    base.order_by(Enrollment.enrolled_at.desc(), Enrollment.id)
                    .offset(params.offset)
                    .limit(params.page_size)
                )
            )
            .scalars()
            .all()
        )
        grades = await grades_for_enrollments(self.db, [item.id for item in enrollments])
        entries = []
        for enrollment in enrollments:
            unit_ids = (
                (
                    await self.db.execute(
                        select(Unit.id)
                        .where(Unit.version_id == enrollment.version_id)
                        .order_by(Unit.position)
                    )
                )
                .scalars()
                .all()
            )
            order = {unit_id: index for index, unit_id in enumerate(unit_ids)}
            assessments = sorted(
                await assessments_in_units(self.db, unit_ids), key=lambda a: order[a.unit_id]
            )
            outcomes = await outcomes_for(self.db, actor.id, assessments)
            items = [
                GradeItem(
                    assessment_id=assessment.id,
                    title=outcome.revision.title,
                    required=outcome.revision.required,
                    score_percent=to_float(outcome.best_score),
                    status=outcome.latest.status if outcome.latest is not None else None,
                    pending=outcome.pending_review,
                    passed=outcome.passed,
                )
                for assessment in assessments
                if (outcome := outcomes.get(assessment.id)) is not None and outcome.revision.graded
            ]
            entries.append(
                GradeEntry(
                    enrollment_id=enrollment.id,
                    version_id=enrollment.version_id,
                    grade_percent=grades.get(enrollment.id),
                    pending_count=sum(1 for item in items if item.pending),
                    assessments=items,
                )
            )
        return paginate(entries, total=total, params=params)
