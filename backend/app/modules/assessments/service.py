from __future__ import annotations

import uuid
from collections.abc import Collection, Mapping, Sequence
from datetime import datetime
from decimal import Decimal

from fastapi import status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError, ErrorCode
from app.core.permissions import ActorProtocol, ensure_active_user
from app.database.base import utc_now
from app.modules.assessments.models import (
    Assessment,
    AssessmentRevision,
    AssessmentType,
    Option,
    Question,
)
from app.modules.assessments.repository import (
    QuestionRecord,
    assessments_in_units,
    current_revision,
    current_revisions,
    questions_for,
    revision_has_submissions,
    submission_counts,
)
from app.modules.assessments.schemas import Assessment as AssessmentDTO
from app.modules.assessments.schemas import (
    CreateAssessmentRequest,
    LearnerAssessment,
    LearnerQuestion,
    OptionDTO,
    OptionInput,
    QuestionInput,
    SelectionMode,
    UpdateAssessmentRequest,
)
from app.modules.assessments.schemas import Question as QuestionDTO
from app.modules.content.models import Unit
from app.modules.courses.access import (
    ensure_course_staff,
    ensure_version_editable,
    get_version_or_404,
    is_course_staff,
)
from app.modules.courses.models import CourseVersion
from app.modules.files.models import FilePurpose
from app.modules.files.service import ALLOWED_MIME_TYPES
from app.modules.grading.policy import Outcome, as_utc, outcomes_for
from app.modules.progress.service import ensure_unit_content_access
from app.modules.submissions.models import Submission


def to_decimal(value: float | None) -> Decimal | None:
    return None if value is None else Decimal(str(round(value, 2)))


def to_float(value: Decimal | None) -> float | None:
    return None if value is None else float(value)


def _not_found() -> AppError:
    return AppError(
        status_code=status.HTTP_404_NOT_FOUND,
        code=ErrorCode.NOT_FOUND,
        message="Assessment not found.",
    )


def _selection_mode(record: QuestionRecord) -> SelectionMode:
    return "single" if len(record.correct_ids) == 1 else "multiple"


def _learner_question(record: QuestionRecord) -> LearnerQuestion:
    return LearnerQuestion(
        id=record.question.id,
        text=record.question.text,
        position=record.question.position,
        points=float(record.question.points),
        selection_mode=_selection_mode(record),
        options=[OptionDTO(id=option.id, text=option.text) for option in record.options],
    )


def _staff_question(record: QuestionRecord) -> QuestionDTO:
    return QuestionDTO(
        **_learner_question(record).model_dump(),
        correct_option_ids=[option.id for option in record.options if option.correct],
    )


def _base_fields(
    assessment: Assessment, unit: Unit, revision: AssessmentRevision
) -> dict[str, object]:
    return {
        "id": assessment.id,
        "unit_id": unit.id,
        "version_id": unit.version_id,
        "revision_id": revision.id,
        "type": revision.type,
        "title": revision.title,
        "instructions": revision.instructions,
        "required": revision.required,
        "graded": revision.graded,
        "review_required": revision.review_required,
        "notify_tutor": revision.notify_tutor,
        "pass_mark": to_float(revision.pass_mark),
        "deadline": as_utc(revision.deadline) if revision.deadline is not None else None,
        "max_attempts": revision.max_attempts,
    }


def validate_settings(
    kind: AssessmentType,
    *,
    graded: bool,
    review_required: bool,
    pass_mark: float | None,
    max_attempts: int | None,
    questions: Sequence[QuestionInput],
    deadline_error: str | None = None,
) -> dict[str, str]:
    errors: dict[str, str] = {}
    if pass_mark is not None and not graded:
        errors["pass_mark"] = "A pass mark needs a graded assessment."
    if kind == AssessmentType.MCQ:
        if review_required:
            errors["review_required"] = "Multiple-choice assessments are graded automatically."
        if not questions:
            errors["questions"] = "Add at least one question."
        for index, question in enumerate(questions):
            if len(question.options) < 2:
                errors[f"questions.{index}.options"] = "Each question needs 2 to 10 options."
            elif not any(option.correct for option in question.options):
                errors[f"questions.{index}.options"] = "Mark at least one option as correct."
    elif questions:
        errors["questions"] = "Only multiple-choice assessments have questions."
    if kind == AssessmentType.PRACTICAL and graded and not review_required:
        errors["review_required"] = "A graded practical needs a tutor review to get a score."
    if kind == AssessmentType.EXERCISE:
        if graded:
            errors["graded"] = "Exercises are not graded."
        if review_required:
            errors["review_required"] = "Exercises are not reviewed."
        if max_attempts is not None:
            errors["max_attempts"] = "Exercises have no attempt limit."
    if deadline_error:
        errors["deadline"] = deadline_error
    return errors


def _raise_if(errors: Mapping[str, str]) -> None:
    if errors:
        raise AppError(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            code=ErrorCode.VALIDATION_ERROR,
            message="Invalid assessment settings.",
            field_errors=dict(errors),
        )


def _deadline_error(deadline: datetime | None) -> str | None:
    if deadline is not None and as_utc(deadline) <= utc_now():
        return "The deadline must be in the future."
    return None


def _as_inputs(records: Sequence[QuestionRecord]) -> list[QuestionInput]:
    return [
        QuestionInput(
            text=record.question.text,
            points=float(record.question.points),
            options=[
                OptionInput(text=option.text, correct=option.correct) for option in record.options
            ],
        )
        for record in records
    ]


async def _delete_assessment_rows(db: AsyncSession, assessment_ids: Collection[uuid.UUID]) -> None:
    ids = list(assessment_ids)
    revision_ids = select(AssessmentRevision.id).where(AssessmentRevision.assessment_id.in_(ids))
    question_ids = select(Question.id).where(Question.revision_id.in_(revision_ids))
    await db.execute(delete(Option).where(Option.question_id.in_(question_ids)))
    await db.execute(delete(Question).where(Question.revision_id.in_(revision_ids)))
    await db.execute(delete(AssessmentRevision).where(AssessmentRevision.assessment_id.in_(ids)))
    await db.execute(delete(Assessment).where(Assessment.id.in_(ids)))


async def delete_unit_assessments(db: AsyncSession, unit_id: uuid.UUID) -> None:
    """Delete a unit's assessments, refusing if any learner has submitted to them."""
    assessments = await assessments_in_units(db, [unit_id])
    if not assessments:
        return
    ids = [item.id for item in assessments]
    if sum((await submission_counts(db, ids)).values()):
        raise AppError(
            status_code=status.HTTP_409_CONFLICT,
            code=ErrorCode.CONFLICT,
            message="This unit has assessment submissions and cannot be deleted.",
        )
    await _delete_assessment_rows(db, ids)


class AssessmentService:
    def __init__(self, db: AsyncSession, settings: Settings) -> None:
        self.db = db
        self.settings = settings

    # ----------------------------------------------------------------- loading

    async def unit_and_version(self, unit_id: uuid.UUID) -> tuple[Unit, CourseVersion]:
        unit = await self.db.get(Unit, unit_id)
        if unit is None:
            raise AppError(
                status_code=status.HTTP_404_NOT_FOUND,
                code=ErrorCode.NOT_FOUND,
                message="Unit not found.",
            )
        return unit, await get_version_or_404(self.db, unit.version_id)

    async def load(
        self, assessment_id: uuid.UUID, *, for_update: bool = False
    ) -> tuple[Assessment, Unit, CourseVersion]:
        stmt = select(Assessment).where(Assessment.id == assessment_id)
        if for_update:
            stmt = stmt.with_for_update()
        assessment = (await self.db.execute(stmt)).scalar_one_or_none()
        if assessment is None:
            raise _not_found()
        unit, version = await self.unit_and_version(assessment.unit_id)
        return assessment, unit, version

    # ------------------------------------------------------------------- DTOs

    async def staff_dtos(
        self,
        assessments: Sequence[Assessment],
        units: Mapping[uuid.UUID, Unit],
        *,
        revision_for: Mapping[uuid.UUID, AssessmentRevision] | None = None,
    ) -> list[AssessmentDTO]:
        ids = [item.id for item in assessments]
        revisions = await current_revisions(self.db, ids)
        if revision_for:
            revisions.update(revision_for)
        questions = await questions_for(self.db, [item.id for item in revisions.values()])
        counts = await submission_counts(self.db, ids)
        result = []
        for assessment in assessments:
            revision = revisions[assessment.id]
            result.append(
                AssessmentDTO(
                    **_base_fields(assessment, units[assessment.unit_id], revision),
                    revision_number=revision.number,
                    questions=[_staff_question(item) for item in questions[revision.id]],
                    submission_count=counts.get(assessment.id, 0),
                    created_at=assessment.created_at,
                    updated_at=assessment.updated_at,
                )
            )
        return result

    async def learner_dtos(
        self,
        learner_id: uuid.UUID,
        assessments: Sequence[Assessment],
        units: Mapping[uuid.UUID, Unit],
        *,
        locked_unit_ids: Collection[uuid.UUID] = frozenset(),
        revision_for: Mapping[uuid.UUID, AssessmentRevision] | None = None,
    ) -> list[LearnerAssessment]:
        """Learner views. `revision_for` shows a specific (older) revision's content, e.g. the
        one a submission answered; standing is always judged against the current revision."""
        outcomes = await outcomes_for(self.db, learner_id, assessments)
        shown = {aid: outcome.revision for aid, outcome in outcomes.items()}
        if revision_for:
            shown.update(revision_for)
        visible = [shown[item.id].id for item in assessments if item.unit_id not in locked_unit_ids]
        questions = await questions_for(self.db, visible)
        return [
            self._learner_dto(
                assessment,
                units[assessment.unit_id],
                shown[assessment.id],
                outcomes[assessment.id],
                questions[shown[assessment.id].id],
                locked=assessment.unit_id in locked_unit_ids,
            )
            for assessment in assessments
        ]

    def _learner_dto(
        self,
        assessment: Assessment,
        unit: Unit,
        revision: AssessmentRevision,
        outcome: Outcome,
        questions: Sequence[QuestionRecord],
        *,
        locked: bool,
    ) -> LearnerAssessment:
        practical = revision.type == AssessmentType.PRACTICAL
        return LearnerAssessment(
            **_base_fields(assessment, unit, revision),
            questions=[] if locked else [_learner_question(item) for item in questions],
            attempts_used=outcome.attempts_used,
            attempts_remaining=outcome.attempts_remaining,
            can_submit=outcome.can_submit and not locked,
            allowed_mime_types=(
                sorted(ALLOWED_MIME_TYPES[FilePurpose.SUBMISSION]) if practical else []
            ),
            max_file_bytes=self.settings.max_submission_bytes if practical else None,
            best_score_percent=to_float(outcome.best_score),
            passed=outcome.passed,
            requirement_met=outcome.requirement_met,
            locked=locked,
        )

    async def dto_for(
        self, actor: ActorProtocol, assessment: Assessment, unit: Unit, version: CourseVersion
    ) -> AssessmentDTO | LearnerAssessment:
        if await is_course_staff(self.db, actor, version.course_id):
            return (await self.staff_dtos([assessment], {unit.id: unit}))[0]
        return (await self.learner_dtos(actor.id, [assessment], {unit.id: unit}))[0]

    # ------------------------------------------------------------------ reads

    async def list_for_unit(
        self, actor: ActorProtocol, unit_id: uuid.UUID
    ) -> list[AssessmentDTO] | list[LearnerAssessment]:
        ensure_active_user(actor)
        unit, version = await self.unit_and_version(unit_id)
        assessments = await assessments_in_units(self.db, [unit.id])
        if await is_course_staff(self.db, actor, version.course_id):
            return await self.staff_dtos(assessments, {unit.id: unit})
        await ensure_unit_content_access(self.db, actor, unit, version)
        return await self.learner_dtos(actor.id, assessments, {unit.id: unit})

    async def get(
        self, actor: ActorProtocol, assessment_id: uuid.UUID
    ) -> AssessmentDTO | LearnerAssessment:
        ensure_active_user(actor)
        assessment, unit, version = await self.load(assessment_id)
        await ensure_unit_content_access(self.db, actor, unit, version)
        return await self.dto_for(actor, assessment, unit, version)

    # --------------------------------------------------------------- mutations

    async def _add_questions(
        self, revision_id: uuid.UUID, questions: Sequence[QuestionInput]
    ) -> None:
        for position, item in enumerate(questions, start=1):
            question = Question(
                revision_id=revision_id,
                text=item.text,
                position=position,
                points=to_decimal(item.points),
            )
            self.db.add(question)
            await self.db.flush()
            for option_position, option in enumerate(item.options, start=1):
                self.db.add(
                    Option(
                        question_id=question.id,
                        text=option.text,
                        position=option_position,
                        correct=option.correct,
                    )
                )
        await self.db.flush()

    async def create(
        self, actor: ActorProtocol, unit_id: uuid.UUID, data: CreateAssessmentRequest
    ) -> AssessmentDTO:
        unit, version = await self.unit_and_version(unit_id)
        await ensure_course_staff(self.db, actor, version.course_id)
        ensure_version_editable(version)

        graded = data.graded if data.graded is not None else data.type == AssessmentType.MCQ
        _raise_if(
            validate_settings(
                data.type,
                graded=graded,
                review_required=data.review_required,
                pass_mark=data.pass_mark,
                max_attempts=data.max_attempts,
                questions=data.questions,
                deadline_error=_deadline_error(data.deadline),
            )
        )

        assessment = Assessment(unit_id=unit.id)
        self.db.add(assessment)
        await self.db.flush()
        revision = AssessmentRevision(
            assessment_id=assessment.id,
            number=1,
            type=data.type,
            title=data.title,
            instructions=data.instructions,
            required=data.required,
            graded=graded,
            review_required=data.review_required,
            notify_tutor=data.notify_tutor,
            pass_mark=to_decimal(data.pass_mark),
            deadline=data.deadline,
            max_attempts=data.max_attempts,
            created_by=actor.id,
        )
        self.db.add(revision)
        await self.db.flush()
        await self._add_questions(revision.id, data.questions)
        return (await self.staff_dtos([assessment], {unit.id: unit}))[0]

    async def update(
        self, actor: ActorProtocol, assessment_id: uuid.UUID, data: UpdateAssessmentRequest
    ) -> AssessmentDTO:
        assessment, unit, version = await self.load(assessment_id, for_update=True)
        await ensure_course_staff(self.db, actor, version.course_id)
        ensure_version_editable(version)

        fields = data.model_fields_set
        not_nullable = ("title", "required", "graded", "review_required", "notify_tutor")
        nulls = [name for name in not_nullable if name in fields and getattr(data, name) is None]
        if "questions" in fields and data.questions is None:
            nulls.append("questions")
        if nulls:
            _raise_if({name: "This field cannot be null." for name in nulls})

        current = await current_revision(self.db, assessment.id)

        def pick(name: str) -> object:
            return getattr(data, name) if name in fields else getattr(current, name)

        pass_mark = data.pass_mark if "pass_mark" in fields else to_float(current.pass_mark)
        deadline = data.deadline if "deadline" in fields else current.deadline
        deadline_changed = data.deadline is not None and (
            current.deadline is None or as_utc(current.deadline) != data.deadline
        )
        if data.questions is not None:
            questions = data.questions
        else:
            questions = _as_inputs((await questions_for(self.db, [current.id]))[current.id])
        graded = bool(pick("graded"))
        review_required = bool(pick("review_required"))
        max_attempts = data.max_attempts if "max_attempts" in fields else current.max_attempts
        _raise_if(
            validate_settings(
                current.type,
                graded=graded,
                review_required=review_required,
                pass_mark=pass_mark,
                max_attempts=max_attempts,
                questions=questions,
                deadline_error=_deadline_error(deadline) if deadline_changed else None,
            )
        )

        values = {
            "title": pick("title"),
            "instructions": pick("instructions"),
            "required": bool(pick("required")),
            "graded": graded,
            "review_required": review_required,
            "notify_tutor": bool(pick("notify_tutor")),
            "pass_mark": to_decimal(pass_mark),
            "deadline": deadline,
            "max_attempts": max_attempts,
        }

        if await revision_has_submissions(self.db, current.id):
            # Submissions reference the current revision: keep it intact and add a new one.
            revision = AssessmentRevision(
                assessment_id=assessment.id,
                number=current.number + 1,
                type=current.type,
                created_by=actor.id,
                **values,
            )
            self.db.add(revision)
            await self.db.flush()
            await self._add_questions(revision.id, questions)
        else:
            for name, value in values.items():
                setattr(current, name, value)
            if data.questions is not None:
                question_ids = select(Question.id).where(Question.revision_id == current.id)
                await self.db.execute(delete(Option).where(Option.question_id.in_(question_ids)))
                await self.db.execute(delete(Question).where(Question.revision_id == current.id))
                await self._add_questions(current.id, data.questions)

        assessment.updated_at = utc_now()
        await self.db.flush()
        return (await self.staff_dtos([assessment], {unit.id: unit}))[0]

    async def delete(self, actor: ActorProtocol, assessment_id: uuid.UUID) -> None:
        assessment, _unit, version = await self.load(assessment_id, for_update=True)
        await ensure_course_staff(self.db, actor, version.course_id)
        ensure_version_editable(version)
        existing = await self.db.scalar(
            select(Submission.id).where(Submission.assessment_id == assessment.id).limit(1)
        )
        if existing is not None:
            raise AppError(
                status_code=status.HTTP_409_CONFLICT,
                code=ErrorCode.CONFLICT,
                message="This assessment has submissions and cannot be deleted.",
            )
        await _delete_assessment_rows(self.db, [assessment.id])
        await self.db.flush()
