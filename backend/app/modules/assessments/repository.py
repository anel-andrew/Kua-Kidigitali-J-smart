"""Queries that load assessment records (revisions, questions, options) for the services."""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Collection
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.assessments.models import Assessment, AssessmentRevision, Option, Question
from app.modules.submissions.models import Submission


@dataclass(slots=True)
class QuestionRecord:
    question: Question
    options: list[Option]

    @property
    def correct_ids(self) -> set[uuid.UUID]:
        return {option.id for option in self.options if option.correct}


async def current_revisions(
    db: AsyncSession, assessment_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, AssessmentRevision]:
    """The current (highest-numbered) revision of each assessment."""
    if not assessment_ids:
        return {}
    latest = (
        select(
            AssessmentRevision.assessment_id,
            func.max(AssessmentRevision.number).label("number"),
        )
        .where(AssessmentRevision.assessment_id.in_(list(assessment_ids)))
        .group_by(AssessmentRevision.assessment_id)
        .subquery()
    )
    rows = await db.execute(
        select(AssessmentRevision).join(
            latest,
            (AssessmentRevision.assessment_id == latest.c.assessment_id)
            & (AssessmentRevision.number == latest.c.number),
        )
    )
    return {revision.assessment_id: revision for revision in rows.scalars().all()}


async def current_revision(db: AsyncSession, assessment_id: uuid.UUID) -> AssessmentRevision:
    revisions = await current_revisions(db, [assessment_id])
    return revisions[assessment_id]


async def questions_for(
    db: AsyncSession, revision_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, list[QuestionRecord]]:
    """Questions (in order) with their options (in order), keyed by revision ID."""
    result: dict[uuid.UUID, list[QuestionRecord]] = defaultdict(list)
    if not revision_ids:
        return result
    questions = (
        (
            await db.execute(
                select(Question)
                .where(Question.revision_id.in_(list(revision_ids)))
                .order_by(Question.revision_id, Question.position)
            )
        )
        .scalars()
        .all()
    )
    if not questions:
        return result
    options_by_question: dict[uuid.UUID, list[Option]] = defaultdict(list)
    option_rows = await db.execute(
        select(Option)
        .where(Option.question_id.in_([question.id for question in questions]))
        .order_by(Option.question_id, Option.position)
    )
    for option in option_rows.scalars().all():
        options_by_question[option.question_id].append(option)
    for question in questions:
        result[question.revision_id].append(
            QuestionRecord(question=question, options=options_by_question[question.id])
        )
    return result


async def assessments_in_units(
    db: AsyncSession, unit_ids: Collection[uuid.UUID]
) -> list[Assessment]:
    if not unit_ids:
        return []
    rows = await db.execute(
        select(Assessment)
        .where(Assessment.unit_id.in_(list(unit_ids)))
        .order_by(Assessment.created_at, Assessment.id)
    )
    return list(rows.scalars().all())


async def submission_counts(
    db: AsyncSession, assessment_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, int]:
    if not assessment_ids:
        return {}
    rows = await db.execute(
        select(Submission.assessment_id, func.count())
        .where(Submission.assessment_id.in_(list(assessment_ids)))
        .group_by(Submission.assessment_id)
    )
    return {assessment_id: int(count) for assessment_id, count in rows.all()}


async def revision_has_submissions(db: AsyncSession, revision_id: uuid.UUID) -> bool:
    count = await db.scalar(
        select(func.count()).select_from(Submission).where(Submission.revision_id == revision_id)
    )
    return bool(count)
