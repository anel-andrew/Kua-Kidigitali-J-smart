from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.core.config import Settings, get_settings
from app.core.pagination import PageParams, PaginatedResponse, get_page_params
from app.core.permissions import get_current_user, get_optional_current_user
from app.database.session import DbSession
from app.integrations.storage.local import StorageDep
from app.modules.auth.models import User as UserModel
from app.modules.auth.schemas import User
from app.modules.courses.models import AccessType, VersionStatus
from app.modules.courses.schemas import (
    AssignTutorsRequest,
    CreateCourseRequest,
    UpdateVersionRequest,
    Version,
    VersionSummary,
)
from app.modules.courses.service import CourseService

router = APIRouter(tags=["courses"])


def get_course_service(
    db: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
    storage: StorageDep,
) -> CourseService:
    return CourseService(db, settings, storage)


CourseServiceDep = Annotated[CourseService, Depends(get_course_service)]
CurrentUserDep = Annotated[UserModel, Depends(get_current_user)]
OptionalUserDep = Annotated[UserModel | None, Depends(get_optional_current_user)]
PageParamsDep = Annotated[PageParams, Depends(get_page_params)]


@router.get(
    "/courses",
    response_model=PaginatedResponse[VersionSummary],
    summary="Public catalogue: latest published edition of each course",
)
async def list_catalogue(
    params: PageParamsDep,
    actor: OptionalUserDep,
    service: CourseServiceDep,
    search: Annotated[str | None, Query(max_length=200)] = None,
    tag: Annotated[str | None, Query(max_length=50)] = None,
    access_type: AccessType | None = None,
) -> PaginatedResponse[VersionSummary]:
    return await service.list_catalogue(
        actor, params=params, search=search, tag=tag, access_type=access_type
    )


@router.post(
    "/courses",
    response_model=Version,
    status_code=status.HTTP_201_CREATED,
    summary="Create a course and its first draft version (super_admin or tutor)",
)
async def create_course(
    payload: CreateCourseRequest, actor: CurrentUserDep, service: CourseServiceDep
) -> Version:
    return await service.create_course(actor, payload)


@router.get(
    "/staff/courses",
    response_model=PaginatedResponse[VersionSummary],
    summary="Versions the caller manages, drafts included (staff)",
)
async def list_staff_courses(
    params: PageParamsDep,
    actor: CurrentUserDep,
    service: CourseServiceDep,
    search: Annotated[str | None, Query(max_length=200)] = None,
    status_filter: Annotated[VersionStatus | None, Query(alias="status")] = None,
) -> PaginatedResponse[VersionSummary]:
    return await service.list_staff_courses(
        actor, params=params, search=search, status_filter=status_filter
    )


@router.get(
    "/courses/{id}/tutors",
    response_model=list[User],
    summary="Tutors assigned to a course (super_admin or an assigned tutor)",
)
async def list_tutors(
    id: uuid.UUID, actor: CurrentUserDep, service: CourseServiceDep
) -> list[User]:
    return await service.list_tutors(actor, id)


@router.put(
    "/courses/{id}/tutors",
    response_model=list[User],
    summary="Replace a course's tutor assignments (super_admin)",
)
async def assign_tutors(
    id: uuid.UUID,
    payload: AssignTutorsRequest,
    actor: CurrentUserDep,
    service: CourseServiceDep,
) -> list[User]:
    return await service.assign_tutors(actor, id, payload)


@router.get(
    "/courses/{id}/versions",
    response_model=PaginatedResponse[VersionSummary],
    summary="Versions of a course visible to the caller",
)
async def list_versions(
    id: uuid.UUID,
    params: PageParamsDep,
    actor: CurrentUserDep,
    service: CourseServiceDep,
) -> PaginatedResponse[VersionSummary]:
    return await service.list_versions(actor, id, params=params)


@router.post(
    "/courses/{id}/versions",
    response_model=Version,
    status_code=status.HTTP_201_CREATED,
    summary="Create a blank draft edition (course staff)",
)
async def create_version(
    id: uuid.UUID, actor: CurrentUserDep, service: CourseServiceDep
) -> Version:
    return await service.create_version(actor, id)


@router.get("/versions/{id}", response_model=VersionSummary, summary="Get a course version")
async def get_version(
    id: uuid.UUID, actor: OptionalUserDep, service: CourseServiceDep
) -> VersionSummary:
    return await service.get_version(actor, id)


@router.patch(
    "/versions/{id}", response_model=Version, summary="Edit a course version (course staff)"
)
async def update_version(
    id: uuid.UUID,
    payload: UpdateVersionRequest,
    actor: CurrentUserDep,
    service: CourseServiceDep,
) -> Version:
    return await service.update_version(actor, id, payload)


@router.post(
    "/versions/{id}/publish",
    response_model=Version,
    summary="Publish a draft version after validation (course staff)",
)
async def publish_version(
    id: uuid.UUID, actor: CurrentUserDep, service: CourseServiceDep
) -> Version:
    return await service.publish_version(actor, id)


@router.post(
    "/versions/{id}/archive",
    response_model=Version,
    summary="Archive a published version; existing learners keep access (course staff)",
)
async def archive_version(
    id: uuid.UUID, actor: CurrentUserDep, service: CourseServiceDep
) -> Version:
    return await service.archive_version(actor, id)
