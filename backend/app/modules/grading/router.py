from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.pagination import PageParams, PaginatedResponse, get_page_params
from app.core.permissions import get_current_user
from app.database.session import DbSession
from app.modules.auth.models import User as UserModel
from app.modules.grading.schemas import GradeEntry, ReviewRequest
from app.modules.grading.service import GradingService
from app.modules.submissions.models import SubmissionStatus
from app.modules.submissions.schemas import Submission

router = APIRouter(tags=["grading"])


def get_grading_service(db: DbSession) -> GradingService:
    return GradingService(db)


ServiceDep = Annotated[GradingService, Depends(get_grading_service)]
CurrentUserDep = Annotated[UserModel, Depends(get_current_user)]
PageParamsDep = Annotated[PageParams, Depends(get_page_params)]


@router.patch(
    "/submissions/{id}/review",
    response_model=Submission,
    summary="Save a review draft, publish it, or request a revision (course staff)",
)
async def review_submission(
    id: uuid.UUID, payload: ReviewRequest, actor: CurrentUserDep, service: ServiceDep
) -> Submission:
    return await service.review(actor, id, payload)


@router.get(
    "/review-queue",
    response_model=PaginatedResponse[Submission],
    summary="Submissions awaiting review in the caller's courses, oldest first",
)
async def review_queue(
    params: PageParamsDep,
    actor: CurrentUserDep,
    service: ServiceDep,
    version_id: Annotated[uuid.UUID | None, Query()] = None,
    status_filter: Annotated[SubmissionStatus | None, Query(alias="status")] = None,
) -> PaginatedResponse[Submission]:
    return await service.review_queue(
        actor, params=params, version_id=version_id, status_filter=status_filter
    )


@router.get(
    "/me/grades",
    response_model=PaginatedResponse[GradeEntry],
    summary="The learner's gradebook per enrollment",
)
async def my_grades(
    params: PageParamsDep, actor: CurrentUserDep, service: ServiceDep
) -> PaginatedResponse[GradeEntry]:
    return await service.my_grades(actor, params=params)
