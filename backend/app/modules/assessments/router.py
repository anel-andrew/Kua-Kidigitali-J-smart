from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from app.core.config import Settings, get_settings
from app.core.permissions import get_current_user
from app.database.session import DbSession
from app.modules.assessments.schemas import (
    Assessment,
    CreateAssessmentRequest,
    LearnerAssessment,
    UpdateAssessmentRequest,
)
from app.modules.assessments.service import AssessmentService
from app.modules.auth.models import User as UserModel

router = APIRouter(tags=["assessments"])


def get_assessment_service(
    db: DbSession, settings: Annotated[Settings, Depends(get_settings)]
) -> AssessmentService:
    return AssessmentService(db, settings)


ServiceDep = Annotated[AssessmentService, Depends(get_assessment_service)]
CurrentUserDep = Annotated[UserModel, Depends(get_current_user)]


@router.get(
    "/units/{id}/assessments",
    response_model=list[Assessment] | list[LearnerAssessment],
    summary="Assessments of a unit (staff view, or learner view for an unlocked unit)",
)
async def list_assessments(
    id: uuid.UUID, actor: CurrentUserDep, service: ServiceDep
) -> list[Assessment] | list[LearnerAssessment]:
    return await service.list_for_unit(actor, id)


@router.post(
    "/units/{id}/assessments",
    response_model=Assessment,
    status_code=status.HTTP_201_CREATED,
    summary="Add an assessment to a unit (course staff)",
)
async def create_assessment(
    id: uuid.UUID, payload: CreateAssessmentRequest, actor: CurrentUserDep, service: ServiceDep
) -> Assessment:
    return await service.create(actor, id, payload)


@router.get(
    "/assessments/{id}",
    response_model=Assessment | LearnerAssessment,
    summary="One assessment; learners never receive correct answers",
)
async def get_assessment(
    id: uuid.UUID, actor: CurrentUserDep, service: ServiceDep
) -> Assessment | LearnerAssessment:
    return await service.get(actor, id)


@router.patch(
    "/assessments/{id}",
    response_model=Assessment,
    summary="Edit an assessment; creates a new revision once it has submissions (course staff)",
)
async def update_assessment(
    id: uuid.UUID, payload: UpdateAssessmentRequest, actor: CurrentUserDep, service: ServiceDep
) -> Assessment:
    return await service.update(actor, id, payload)


@router.delete(
    "/assessments/{id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an assessment without submissions (course staff)",
)
async def delete_assessment(id: uuid.UUID, actor: CurrentUserDep, service: ServiceDep) -> Response:
    await service.delete(actor, id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
