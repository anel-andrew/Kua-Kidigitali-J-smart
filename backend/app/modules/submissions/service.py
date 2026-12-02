from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Sequence
from decimal import Decimal

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError, ErrorCode
from app.core.pagination import PageParams, PaginatedResponse, paginate
from app.core.permissions import ActorProtocol, UserRole, ensure_active_user, ensure_roles
from app.database.base import utc_now
from app.integrations.storage.local import ObjectStorage
from app.modules.assessments.models import Assessment, AssessmentRevision, AssessmentType
from app.modules.assessments.repository import (
    QuestionRecord,
    assessments_in_units,
    current_revision,
    questions_for,
)
from app.modules.assessments.service import AssessmentService, to_float
from app.modules.content.models import Unit
from app.modules.content.service import https_url_error
from app.modules.courses.access import (
    assigned_tutor_ids,
    ensure_version_visible,
    get_enrollment,
    is_course_staff,
)
from app.modules.courses.models import CourseVersion
from app.modules.files.models import FilePurpose
from app.modules.files.service import FileService
from app.modules.grading.models import Review
from app.modules.grading.policy import outcomes_for
from app.modules.grading.schemas import Review as ReviewDTO
from app.modules.notifications.models import NotificationType
from app.modules.notifications.service import enqueue_notice
from app.modules.progress.models import Enrollment
from app.modules.progress.service import enrollment_dtos, ensure_unit_content_access, unit_states
from app.modules.submissions.models import (
    Submission,
    SubmissionAnswer,
    SubmissionFile,
    SubmissionStatus,
)
from app.modules.submissions.schemas import (
    Answer,
    CreateSubmissionRequest,
    ExerciseCompletion,
    MyAssessment,
    SubmissionDetail,
)
from app.modules.submissions.schemas import Submission as SubmissionDTO


def _invalid(field_errors: dict[str, str], message: str = "Invalid submission.") -> AppError:
    return AppError(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        code=ErrorCode.VALIDATION_ERROR,
        message=message,
        field_errors=field_errors,
    )


def _not_found() -> AppError:
    return AppError(
        status_code=status.HTTP_404_NOT_FOUND,
        code=ErrorCode.NOT_FOUND,
        message="Submission not found.",
    )


def grade_mcq(
    questions: Sequence[QuestionRecord], answers: dict[uuid.UUID, set[uuid.UUID]]
) -> tuple[Decimal, dict[uuid.UUID, Decimal]]:
    """Exact-set scoring: a question earns its points only if the selected options equal the
    correct options. Returns (score_percent, points awarded per question)."""
    total = sum((record.question.points for record in questions), Decimal(0))
    awarded = {
        record.question.id: (
            record.question.points
            if answers.get(record.question.id, set()) == record.correct_ids
            else Decimal(0)
        )
        for record in questions
    }
    if total <= 0:
        return Decimal(0), awarded
    score = (sum(awarded.values(), Decimal(0)) * 100 / total).quantize(Decimal("0.01"))
    return score, awarded


async def submission_dtos(
    db: AsyncSession, submissions: Sequence[Submission]
) -> list[SubmissionDTO]:
    ids = [item.id for item in submissions]
    answers: dict[uuid.UUID, list[Answer]] = defaultdict(list)
    files: dict[uuid.UUID, list[uuid.UUID]] = defaultdict(list)
    if ids:
        for row in (
            await db.execute(
                select(SubmissionAnswer).where(SubmissionAnswer.submission_id.in_(ids))
            )
        ).scalars():
            answers[row.submission_id].append(
                Answer(
                    question_id=row.question_id,
                    option_ids=[uuid.UUID(value) for value in row.selected_option_ids],
                )
            )
        for submission_id, file_id in (
            await db.execute(
                select(SubmissionFile.submission_id, SubmissionFile.file_id).where(
                    SubmissionFile.submission_id.in_(ids)
                )
            )
        ).all():
            files[submission_id].append(file_id)
    return [
        SubmissionDTO(
            id=item.id,
            assessment_id=item.assessment_id,
            revision_id=item.revision_id,
            learner_id=item.learner_id,
            attempt=item.attempt,
            status=item.status,
            answers=answers[item.id],
            file_ids=files[item.id],
            links=list(item.links),
            score_percent=to_float(item.score_percent),
            feedback=item.feedback,
            submitted_at=item.submitted_at,
            graded_at=item.graded_at,
        )
        for item in submissions
    ]


async def paged_submissions(
    db: AsyncSession, base: object, params: PageParams, *, oldest_first: bool = False
) -> PaginatedResponse[SubmissionDTO]:
    stmt = base  # a Select over Submission
    total = int(
        await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0  # type: ignore[attr-defined]
    )
    order = Submission.submitted_at.asc() if oldest_first else Submission.submitted_at.desc()
    rows = await db.execute(
        stmt.order_by(order, Submission.id)  # type: ignore[attr-defined]
        .offset(params.offset)
        .limit(params.page_size)
    )
    items = await submission_dtos(db, list(rows.scalars().all()))
    return paginate(items, total=total, params=params)


class SubmissionService:
    def __init__(self, db: AsyncSession, settings: Settings, storage: ObjectStorage) -> None:
        self.db = db
        self.assessments = AssessmentService(db, settings)
        self.files = FileService(db, settings, storage)

    # ----------------------------------------------------------------- helpers

    async def _learner_context(
        self, actor: ActorProtocol, assessment_id: uuid.UUID
    ) -> tuple[Assessment, Unit, CourseVersion, Enrollment]:
        """Learner role, entitlement and unlocked unit; locks the enrollment row so attempt
        numbering and limits are checked one request at a time."""
        ensure_roles(actor, (UserRole.LEARNER,))
        assessment, unit, version = await self.assessments.load(assessment_id)
        await ensure_unit_content_access(self.db, actor, unit, version)
        enrollment = await get_enrollment(self.db, version.id, actor)
        assert enrollment is not None  # guaranteed by ensure_unit_content_access
        locked = await self.db.execute(
            select(Enrollment)
            .where(Enrollment.id == enrollment.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return assessment, unit, version, locked.scalar_one()

    async def _by_key(
        self, assessment_id: uuid.UUID, learner_id: uuid.UUID, key: str
    ) -> Submission | None:
        result = await self.db.execute(
            select(Submission).where(
                Submission.assessment_id == assessment_id,
                Submission.learner_id == learner_id,
                Submission.idempotency_key == key,
            )
        )
        return result.scalar_one_or_none()

    async def _dto(self, submission: Submission) -> SubmissionDTO:
        return (await submission_dtos(self.db, [submission]))[0]

    async def _mcq_answers(
        self, revision: AssessmentRevision, data: CreateSubmissionRequest
    ) -> tuple[Decimal, list[SubmissionAnswer]]:
        if data.file_ids or data.links:
            raise _invalid({"file_ids": "Multiple-choice answers take no files or links."})
        questions = (await questions_for(self.db, [revision.id]))[revision.id]
        by_id = {record.question.id: record for record in questions}
        selected: dict[uuid.UUID, set[uuid.UUID]] = {}
        errors: dict[str, str] = {}
        for index, answer in enumerate(data.answers):
            record = by_id.get(answer.question_id)
            if record is None:
                errors[f"answers.{index}.question_id"] = "Unknown question for this revision."
                continue
            if answer.question_id in selected:
                errors[f"answers.{index}.question_id"] = "Each question can be answered once."
                continue
            options = set(answer.option_ids)
            valid = {option.id for option in record.options}
            if not options <= valid:
                errors[f"answers.{index}.option_ids"] = "Unknown option for this question."
                continue
            if len(record.correct_ids) == 1 and len(options) > 1:
                errors[f"answers.{index}.option_ids"] = "Select one option for this question."
                continue
            selected[answer.question_id] = options
        if errors:
            raise _invalid(errors)
        score, awarded = grade_mcq(questions, selected)
        rows = [
            SubmissionAnswer(
                question_id=record.question.id,
                selected_option_ids=sorted(str(value) for value in selected[record.question.id]),
                points_awarded=awarded[record.question.id],
            )
            for record in questions
            if record.question.id in selected
        ]
        return score, rows

    async def _practical_parts(
        self, actor: ActorProtocol, data: CreateSubmissionRequest
    ) -> tuple[list[uuid.UUID], list[str]]:
        if data.answers:
            raise _invalid({"answers": "Practical work is submitted as files or links."})
        if not data.file_ids and not data.links:
            raise _invalid({"file_ids": "Attach at least one file or link."})
        file_ids = list(dict.fromkeys(data.file_ids))
        for index, file_id in enumerate(file_ids):
            await self.files.get_attachable(
                actor, file_id, purpose=FilePurpose.SUBMISSION, field=f"file_ids.{index}"
            )
        links: list[str] = []
        errors: dict[str, str] = {}
        for index, link in enumerate(data.links):
            error = https_url_error(link)
            if error:
                errors[f"links.{index}"] = error
            else:
                links.append(link.strip())
        if errors:
            raise _invalid(errors)
        return file_ids, links

    async def _notify_tutors(
        self, version: CourseVersion, revision: AssessmentRevision, submission: Submission
    ) -> None:
        for tutor_id in await assigned_tutor_ids(self.db, version.course_id):
            await enqueue_notice(
                self.db,
                user_id=tutor_id,
                type=NotificationType.SUBMISSION_RECEIVED,
                title="Kazi mpya imewasilishwa",
                message=f'Mwanafunzi amewasilisha kazi ya "{revision.title}".',
                target_path=f"/submissions/{submission.id}",
                dedupe_key=f"submission:{submission.id}",
            )

    # -------------------------------------------------------------- mutations

    async def submit(
        self,
        actor: ActorProtocol,
        assessment_id: uuid.UUID,
        data: CreateSubmissionRequest,
        idempotency_key: str,
    ) -> tuple[SubmissionDTO, bool]:
        """Record an attempt. Returns (submission, created); a repeated Idempotency-Key returns
        the original attempt with created=False."""
        assessment, _unit, version, enrollment = await self._learner_context(actor, assessment_id)
        existing = await self._by_key(assessment.id, actor.id, idempotency_key)
        if existing is not None:
            return await self._dto(existing), False

        revision = await current_revision(self.db, assessment.id)
        if data.revision_id != revision.id:
            raise AppError(
                status_code=status.HTTP_409_CONFLICT,
                code=ErrorCode.STALE_REVISION,
                message="This assessment changed. Reload it and submit again.",
                field_errors={"revision_id": "Not the current revision."},
            )
        if revision.type == AssessmentType.EXERCISE:
            raise AppError(
                status_code=status.HTTP_400_BAD_REQUEST,
                code=ErrorCode.INVALID_OPERATION,
                message="Exercises are completed with POST /assessments/{id}/complete.",
            )
        outcome = (await outcomes_for(self.db, actor.id, [assessment]))[assessment.id]
        if outcome.deadline_passed:
            raise AppError(
                status_code=status.HTTP_409_CONFLICT,
                code=ErrorCode.DEADLINE_PASSED,
                message="The deadline for this assessment has passed.",
            )
        if outcome.attempts_remaining == 0:
            raise AppError(
                status_code=status.HTTP_409_CONFLICT,
                code=ErrorCode.ATTEMPTS_EXHAUSTED,
                message="You have used every attempt for this assessment.",
            )

        answers: list[SubmissionAnswer] = []
        file_ids: list[uuid.UUID] = []
        links: list[str] = []
        score: Decimal | None = None
        now = utc_now()
        if revision.type == AssessmentType.MCQ:
            score, answers = await self._mcq_answers(revision, data)
            submission_status = SubmissionStatus.GRADED
        else:
            file_ids, links = await self._practical_parts(actor, data)
            submission_status = (
                SubmissionStatus.AWAITING_REVIEW
                if revision.review_required
                else SubmissionStatus.STORED_UNGRADED
            )

        last_attempt = await self.db.scalar(
            select(func.max(Submission.attempt)).where(
                Submission.assessment_id == assessment.id, Submission.learner_id == actor.id
            )
        )
        submission = Submission(
            assessment_id=assessment.id,
            revision_id=revision.id,
            learner_id=actor.id,
            enrollment_id=enrollment.id,
            attempt=(last_attempt or 0) + 1,
            status=submission_status,
            score_percent=score,
            links=links,
            idempotency_key=idempotency_key,
            submitted_at=now,
            graded_at=now if submission_status == SubmissionStatus.GRADED else None,
        )
        self.db.add(submission)
        # Plain values survive a rollback; ORM attributes are expired by it.
        assessment_key, learner_key = assessment.id, actor.id
        try:
            await self.db.flush()
        except IntegrityError:
            # A concurrent request took this attempt number (or this key) first.
            await self.db.rollback()
            existing = await self._by_key(assessment_key, learner_key, idempotency_key)
            if existing is not None:
                return await self._dto(existing), False
            raise AppError(
                status_code=status.HTTP_409_CONFLICT,
                code=ErrorCode.CONFLICT,
                message="Another attempt was submitted at the same time. Reload and retry.",
            ) from None

        for answer in answers:
            answer.submission_id = submission.id
            self.db.add(answer)
        for file_id in file_ids:
            self.db.add(SubmissionFile(submission_id=submission.id, file_id=file_id))
        await self.db.flush()
        if revision.notify_tutor:
            await self._notify_tutors(version, revision, submission)
        return await self._dto(submission), True

    async def complete_exercise(
        self, actor: ActorProtocol, assessment_id: uuid.UUID
    ) -> ExerciseCompletion:
        """Mark an exercise done (no submission content). Idempotent."""
        assessment, unit, _version, enrollment = await self._learner_context(actor, assessment_id)
        revision = await current_revision(self.db, assessment.id)
        if revision.type != AssessmentType.EXERCISE:
            raise AppError(
                status_code=status.HTTP_400_BAD_REQUEST,
                code=ErrorCode.INVALID_OPERATION,
                message="Only exercises can be completed without a submission.",
            )
        existing = (
            await self.db.execute(
                select(Submission)
                .where(Submission.assessment_id == assessment.id, Submission.learner_id == actor.id)
                .order_by(Submission.attempt)
                .limit(1)
            )
        ).scalar_one_or_none()
        if existing is None:
            outcome = (await outcomes_for(self.db, actor.id, [assessment]))[assessment.id]
            if outcome.deadline_passed:
                raise AppError(
                    status_code=status.HTTP_409_CONFLICT,
                    code=ErrorCode.DEADLINE_PASSED,
                    message="The deadline for this exercise has passed.",
                )
            existing = Submission(
                assessment_id=assessment.id,
                revision_id=revision.id,
                learner_id=actor.id,
                enrollment_id=enrollment.id,
                attempt=1,
                status=SubmissionStatus.SUBMITTED,
                links=[],
            )
            self.db.add(existing)
            await self.db.flush()
        learner_view = (
            await self.assessments.learner_dtos(actor.id, [assessment], {unit.id: unit})
        )[0]
        return ExerciseCompletion(
            assessment=learner_view,
            submission=await self._dto(existing),
            enrollment=(await enrollment_dtos(self.db, [enrollment]))[0],
        )

    # ------------------------------------------------------------------ reads

    async def get_detail(self, actor: ActorProtocol, submission_id: uuid.UUID) -> SubmissionDetail:
        ensure_active_user(actor)
        submission = await self.db.get(Submission, submission_id)
        if submission is None:
            raise _not_found()
        assessment, unit, version = await self.assessments.load(submission.assessment_id)
        revision = await self.db.get(AssessmentRevision, submission.revision_id)
        assert revision is not None
        if await is_course_staff(self.db, actor, version.course_id):
            review = (
                await self.db.execute(select(Review).where(Review.submission_id == submission.id))
            ).scalar_one_or_none()
            staff_view = await self.assessments.staff_dtos(
                [assessment], {unit.id: unit}, revision_for={assessment.id: revision}
            )
            return SubmissionDetail(
                submission=await self._dto(submission),
                assessment=staff_view[0],
                review=(
                    ReviewDTO(
                        id=review.id,
                        submission_id=review.submission_id,
                        tutor_id=review.tutor_id,
                        state=review.state,
                        score_percent=to_float(review.score_percent),
                        feedback=review.feedback,
                        published_at=review.published_at,
                        updated_at=review.updated_at,
                    )
                    if review is not None
                    else None
                ),
            )
        if submission.learner_id != actor.id:
            raise _not_found()
        learner_view = await self.assessments.learner_dtos(
            actor.id, [assessment], {unit.id: unit}, revision_for={assessment.id: revision}
        )
        return SubmissionDetail(
            submission=await self._dto(submission), assessment=learner_view[0], review=None
        )

    async def list_for_assessment(
        self, actor: ActorProtocol, assessment_id: uuid.UUID, *, params: PageParams
    ) -> PaginatedResponse[SubmissionDTO]:
        """Course staff see every learner's attempts; anyone else sees only their own."""
        ensure_active_user(actor)
        assessment, _unit, version = await self.assessments.load(assessment_id)
        base = select(Submission).where(Submission.assessment_id == assessment.id)
        if not await is_course_staff(self.db, actor, version.course_id):
            await ensure_version_visible(self.db, actor, version)
            base = base.where(Submission.learner_id == actor.id)
        return await paged_submissions(self.db, base, params)

    async def list_mine(
        self,
        actor: ActorProtocol,
        *,
        params: PageParams,
        status_filter: SubmissionStatus | None = None,
        version_id: uuid.UUID | None = None,
    ) -> PaginatedResponse[SubmissionDTO]:
        ensure_active_user(actor)
        base = select(Submission).where(Submission.learner_id == actor.id)
        if status_filter is not None:
            base = base.where(Submission.status == status_filter)
        if version_id is not None:
            base = (
                base.join(Assessment, Assessment.id == Submission.assessment_id)
                .join(Unit, Unit.id == Assessment.unit_id)
                .where(Unit.version_id == version_id)
            )
        return await paged_submissions(self.db, base, params)

    async def list_portfolio(
        self, actor: ActorProtocol, *, params: PageParams
    ) -> PaginatedResponse[SubmissionDTO]:
        """The learner's own practical work, graded or not."""
        ensure_active_user(actor)
        base = (
            select(Submission)
            .join(AssessmentRevision, AssessmentRevision.id == Submission.revision_id)
            .where(
                Submission.learner_id == actor.id,
                AssessmentRevision.type == AssessmentType.PRACTICAL,
            )
        )
        return await paged_submissions(self.db, base, params)

    async def list_my_assessments(
        self, actor: ActorProtocol, *, params: PageParams
    ) -> PaginatedResponse[MyAssessment]:
        """Every assessment in the learner's enrolled versions; locked ones carry no questions."""
        ensure_roles(actor, (UserRole.LEARNER,))
        enrollments = (
            (
                await self.db.execute(
                    select(Enrollment)
                    .where(Enrollment.learner_id == actor.id)
                    .order_by(Enrollment.enrolled_at.desc(), Enrollment.id)
                )
            )
            .scalars()
            .all()
        )
        entries: list[tuple[Assessment, Unit, bool]] = []
        for enrollment in enrollments:
            states = await unit_states(self.db, enrollment.version_id, enrollment)
            locked_units = {state.unit.id for state in states if state.locked}
            units = {state.unit.id: state.unit for state in states}
            for assessment in await assessments_in_units(self.db, list(units)):
                entries.append(
                    (assessment, units[assessment.unit_id], assessment.unit_id in locked_units)
                )
        page = entries[params.offset : params.offset + params.page_size]
        if not page:
            return paginate([], total=len(entries), params=params)

        assessments = [item[0] for item in page]
        units = {item[1].id: item[1] for item in page}
        locked_unit_ids = {item[1].id for item in page if item[2]}
        views = await self.assessments.learner_dtos(
            actor.id, assessments, units, locked_unit_ids=locked_unit_ids
        )
        latest_rows = (
            (
                await self.db.execute(
                    select(Submission).where(
                        Submission.learner_id == actor.id,
                        Submission.assessment_id.in_([item.id for item in assessments]),
                    )
                )
            )
            .scalars()
            .all()
        )
        latest: dict[uuid.UUID, Submission] = {}
        for row in latest_rows:
            if row.assessment_id not in latest or row.attempt > latest[row.assessment_id].attempt:
                latest[row.assessment_id] = row
        latest_dtos = {
            dto.assessment_id: dto for dto in await submission_dtos(self.db, list(latest.values()))
        }
        items = [
            MyAssessment(
                assessment=view,
                version_id=units[assessment.unit_id].version_id,
                latest_submission=latest_dtos.get(assessment.id),
                locked=assessment.unit_id in locked_unit_ids,
            )
            for assessment, view in zip(assessments, views, strict=True)
        ]
        return paginate(items, total=len(entries), params=params)
