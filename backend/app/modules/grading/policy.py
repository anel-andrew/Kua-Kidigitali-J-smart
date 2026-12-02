"""Attempt selection (D1) and pass-to-progress (D2) rules, decided 2026-12-02.

D1 (best attempt): an assessment's score is the highest score among the learner's graded
attempts, counting only attempts made against a graded revision. Retrying never lowers a grade.

D2 (must pass until attempts run out): a *required* assessment blocks unit completion until
the learner meets it:
- with a pass mark (graded assessments only): the best score reaches the pass mark;
- without one: any attempt that is not waiting on a revision request (exercises: completion).
It stops blocking, recorded as not passed, once the learner can no longer submit (every attempt
used, or the deadline passed) and no attempt is still waiting for review.

The course grade is the equal-weight mean of the selected scores; assessments without a selected
score (ungraded, pending or not attempted) are excluded, and it is null when none remain.
Attempts returned for revision (`revision_requested`) do not use up an attempt.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.base import utc_now
from app.modules.assessments.models import Assessment, AssessmentRevision, AssessmentType
from app.modules.assessments.repository import assessments_in_units, current_revisions
from app.modules.submissions.models import Submission, SubmissionStatus


def as_utc(value: datetime) -> datetime:
    """SQLite returns naive datetimes; every stored timestamp is UTC."""
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


@dataclass(slots=True)
class Outcome:
    """A learner's standing on one assessment, judged against its current revision."""

    revision: AssessmentRevision
    attempts_used: int
    best_score: Decimal | None
    pending_review: bool
    has_active_submission: bool
    latest: Submission | None
    deadline_passed: bool

    @property
    def attempts_remaining(self) -> int | None:
        if self.revision.type == AssessmentType.EXERCISE or self.revision.max_attempts is None:
            return None
        return max(self.revision.max_attempts - self.attempts_used, 0)

    @property
    def can_submit(self) -> bool:
        """Deadline and attempt checks only; unit locks are checked by the caller."""
        if self.revision.type == AssessmentType.EXERCISE or self.deadline_passed:
            return False
        return self.attempts_remaining != 0

    @property
    def passed(self) -> bool | None:
        if not self.revision.graded or self.revision.pass_mark is None:
            return None
        if self.best_score is None:
            return None
        return self.best_score >= self.revision.pass_mark

    @property
    def requirement_met(self) -> bool:
        """D2: whether this assessment no longer blocks completing its unit."""
        if not self.revision.required:
            return True
        if self.revision.type == AssessmentType.EXERCISE:
            return self.has_active_submission or self.deadline_passed
        if self.revision.graded and self.revision.pass_mark is not None:
            met = self.passed is True
        else:
            met = self.has_active_submission
        if met:
            return True
        return not self.can_submit and not self.pending_review


def compute_outcome(
    revision: AssessmentRevision,
    submissions: Sequence[Submission],
    graded_revision_ids: Collection[uuid.UUID],
    now: datetime,
) -> Outcome:
    counted = [item for item in submissions if item.status != SubmissionStatus.REVISION_REQUESTED]
    scores = [
        item.score_percent
        for item in submissions
        if item.status == SubmissionStatus.GRADED
        and item.score_percent is not None
        and item.revision_id in graded_revision_ids
    ]
    return Outcome(
        revision=revision,
        attempts_used=len(counted),
        best_score=max(scores, default=None),
        pending_review=any(item.status == SubmissionStatus.AWAITING_REVIEW for item in submissions),
        has_active_submission=bool(counted),
        latest=max(submissions, key=lambda item: item.attempt, default=None),
        deadline_passed=revision.deadline is not None and as_utc(revision.deadline) <= now,
    )


async def outcomes_for(
    db: AsyncSession,
    learner_id: uuid.UUID,
    assessments: Sequence[Assessment],
    *,
    now: datetime | None = None,
) -> dict[uuid.UUID, Outcome]:
    if not assessments:
        return {}
    now = now or utc_now()
    ids = [item.id for item in assessments]
    revisions = await current_revisions(db, ids)
    submissions = (
        (
            await db.execute(
                select(Submission).where(
                    Submission.assessment_id.in_(ids), Submission.learner_id == learner_id
                )
            )
        )
        .scalars()
        .all()
    )
    revision_ids = {item.revision_id for item in submissions}
    graded_ids: set[uuid.UUID] = set()
    if revision_ids:
        graded_ids = set(
            (
                await db.execute(
                    select(AssessmentRevision.id).where(
                        AssessmentRevision.id.in_(revision_ids),
                        AssessmentRevision.graded.is_(True),
                    )
                )
            )
            .scalars()
            .all()
        )
    by_assessment: dict[uuid.UUID, list[Submission]] = defaultdict(list)
    for item in submissions:
        by_assessment[item.assessment_id].append(item)
    return {
        assessment_id: compute_outcome(
            revisions[assessment_id], by_assessment[assessment_id], graded_ids, now
        )
        for assessment_id in ids
        if assessment_id in revisions
    }


async def unmet_required_assessments(
    db: AsyncSession, learner_id: uuid.UUID, unit_id: uuid.UUID
) -> list[uuid.UUID]:
    """IDs of required assessments in the unit that still block its completion (D2)."""
    assessments = await assessments_in_units(db, [unit_id])
    outcomes = await outcomes_for(db, learner_id, assessments)
    return [
        assessment.id
        for assessment in assessments
        if assessment.id in outcomes and not outcomes[assessment.id].requirement_met
    ]


async def grades_for_enrollments(
    db: AsyncSession, enrollment_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, float | None]:
    """Course grade per enrollment: equal-weight mean of best graded scores (D1)."""
    grades: dict[uuid.UUID, float | None] = dict.fromkeys(enrollment_ids)
    if not enrollment_ids:
        return grades
    rows = await db.execute(
        select(Submission.enrollment_id, Submission.assessment_id, Submission.score_percent)
        .join(AssessmentRevision, AssessmentRevision.id == Submission.revision_id)
        .where(
            Submission.enrollment_id.in_(list(enrollment_ids)),
            Submission.status == SubmissionStatus.GRADED,
            Submission.score_percent.is_not(None),
            AssessmentRevision.graded.is_(True),
        )
    )
    best: dict[uuid.UUID, dict[uuid.UUID, Decimal]] = defaultdict(dict)
    for enrollment_id, assessment_id, score in rows.all():
        current = best[enrollment_id].get(assessment_id)
        if current is None or score > current:
            best[enrollment_id][assessment_id] = score
    for enrollment_id, scores in best.items():
        mean = sum((Decimal(str(value)) for value in scores.values()), Decimal(0)) / len(scores)
        grades[enrollment_id] = float(mean.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    return grades
