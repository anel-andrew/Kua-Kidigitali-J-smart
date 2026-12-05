from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from app.core.pagination import PageParams, PaginatedResponse, get_page_params
from app.core.permissions import get_current_user
from app.database.session import DbSession
from app.modules.auth.models import User as UserModel
from app.modules.progress.schemas import Enrollment, UnitEntitlement
from app.modules.progress.service import ProgressService

router = APIRouter(tags=["enrollment"])


def get_progress_service(db: DbSession) -> ProgressService:
    return ProgressService(db)


ProgressServiceDep = Annotated[ProgressService, Depends(get_progress_service)]
CurrentUserDep = Annotated[UserModel, Depends(get_current_user)]
PageParamsDep = Annotated[PageParams, Depends(get_page_params)]


@router.post(
    "/versions/{id}/enroll",
    response_model=Enrollment,
    status_code=status.HTTP_201_CREATED,
    responses={200: {"model": Enrollment, "description": "Already enrolled (idempotent)"}},
    summary="Enrol in a free published course version (learner)",
)
async def enroll(
    id: uuid.UUID,
    response: Response,
    actor: CurrentUserDep,
    service: ProgressServiceDep,
) -> Enrollment:
    enrollment, created = await service.enroll_free(actor, id)
    if not created:
        response.status_code = status.HTTP_200_OK
    return enrollment


@router.get(
    "/me/enrollments",
    response_model=PaginatedResponse[Enrollment],
    summary="List the authenticated learner's enrollments",
)
async def list_my_enrollments(
    params: PageParamsDep,
    actor: CurrentUserDep,
    service: ProgressServiceDep,
) -> PaginatedResponse[Enrollment]:
    return await service.list_my_enrollments(actor, params=params)


@router.get(
    "/me/unit-entitlements",
    response_model=PaginatedResponse[UnitEntitlement],
    summary="List individually purchased modules owned by the authenticated learner",
)
async def list_my_unit_entitlements(
    params: PageParamsDep,
    actor: CurrentUserDep,
    service: ProgressServiceDep,
) -> PaginatedResponse[UnitEntitlement]:
    return await service.list_my_unit_entitlements(actor, params=params)


@router.post(
    "/units/{id}/complete",
    response_model=Enrollment,
    summary="Mark an unlocked unit complete (learner)",
)
async def complete_unit(
    id: uuid.UUID,
    actor: CurrentUserDep,
    service: ProgressServiceDep,
) -> Enrollment:
    return await service.complete_unit(actor, id)
