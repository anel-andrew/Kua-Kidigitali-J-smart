from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Response, status

from app.core.config import Settings, get_settings
from app.core.pagination import PageParams, PaginatedResponse, get_page_params
from app.core.permissions import get_current_user
from app.database.session import DbSession
from app.integrations.storage.local import StorageDep
from app.modules.auth.models import User as UserModel
from app.modules.submissions.models import SubmissionStatus
from app.modules.submissions.schemas import (
    CreateSubmissionRequest,
    ExerciseCompletion,
    MyAssessment,
    Submission,
    SubmissionDetail,
)
from app.modules.submissions.service import SubmissionService

router = APIRouter(tags=["submissions"])


def get_submission_service(
    db: DbSession, settings: Annotated[Settings, Depends(get_settings)], storage: StorageDep
) -> SubmissionService:
    return SubmissionService(db, settings, storage)


ServiceDep = Annotated[SubmissionService, Depends(get_submission_service)]
CurrentUserDep = Annotated[UserModel, Depends(get_current_user)]
PageParamsDep = Annotated[PageParams, Depends(get_page_params)]


@router.post(
    "/assessments/{id}/submissions",
    response_model=Submission,
    status_code=status.HTTP_201_CREATED,
    responses={200: {"model": Submission, "description": "Same Idempotency-Key: original attempt"}},
    summary="Submit an attempt (learner). A stale revision_id returns 409 STALE_REVISION",
)
async def submit_attempt(
    id: uuid.UUID,
    payload: CreateSubmissionRequest,
    response: Response,
    actor: CurrentUserDep,
    service: ServiceDep,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=100)],
) -> Submission:
    submission, created = await service.submit(actor, id, payload, idempotency_key)
    if not created:
        response.status_code = status.HTTP_200_OK
    return submission


@router.post(
    "/assessments/{id}/complete",
    response_model=ExerciseCompletion,
    summary="Mark an exercise complete (learner; exercises only; idempotent)",
)
async def complete_exercise(
    id: uuid.UUID, actor: CurrentUserDep, service: ServiceDep
) -> ExerciseCompletion:
    return await service.complete_exercise(actor, id)


@router.get(
    "/assessments/{id}/submissions",
    response_model=PaginatedResponse[Submission],
    summary="Attempts at an assessment (course staff: all learners; learners: their own)",
)
async def list_assessment_submissions(
    id: uuid.UUID, params: PageParamsDep, actor: CurrentUserDep, service: ServiceDep
) -> PaginatedResponse[Submission]:
    return await service.list_for_assessment(actor, id, params=params)


@router.get(
    "/submissions/{id}",
    response_model=SubmissionDetail,
    summary="A submission with its revision (owner or course staff; review is staff-only)",
)
async def get_submission(
    id: uuid.UUID, actor: CurrentUserDep, service: ServiceDep
) -> SubmissionDetail:
    return await service.get_detail(actor, id)


@router.get(
    "/me/submissions",
    response_model=PaginatedResponse[Submission],
    summary="The caller's own submissions",
)
async def list_my_submissions(
    params: PageParamsDep,
    actor: CurrentUserDep,
    service: ServiceDep,
    status_filter: Annotated[SubmissionStatus | None, Query(alias="status")] = None,
    version_id: Annotated[uuid.UUID | None, Query()] = None,
) -> PaginatedResponse[Submission]:
    return await service.list_mine(
        actor, params=params, status_filter=status_filter, version_id=version_id
    )


@router.get(
    "/me/portfolio",
    response_model=PaginatedResponse[Submission],
    summary="The caller's practical work, including ungraded work",
)
async def list_my_portfolio(
    params: PageParamsDep, actor: CurrentUserDep, service: ServiceDep
) -> PaginatedResponse[Submission]:
    return await service.list_portfolio(actor, params=params)


@router.get(
    "/me/assessments",
    response_model=PaginatedResponse[MyAssessment],
    summary="Assessments across the learner's enrolled versions, with standing and locks",
)
async def list_my_assessments(
    params: PageParamsDep, actor: CurrentUserDep, service: ServiceDep
) -> PaginatedResponse[MyAssessment]:
    return await service.list_my_assessments(actor, params=params)
