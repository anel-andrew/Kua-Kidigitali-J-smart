from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.core.config import Settings, get_settings
from app.core.pagination import PageParams, PaginatedResponse, get_page_params
from app.core.permissions import UserRole, require_roles
from app.database.session import DbSession
from app.integrations.storage.local import StorageDep
from app.modules.auth.models import User as UserModel
from app.modules.team.schemas import (
    CreateTeamMemberRequest,
    TeamMember,
    UpdateTeamMemberRequest,
)
from app.modules.team.service import TeamService

router = APIRouter(tags=["team"])


def get_team_service(
    db: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
    storage: StorageDep,
) -> TeamService:
    return TeamService(db, settings, storage)


ServiceDep = Annotated[TeamService, Depends(get_team_service)]
SuperAdminDep = Annotated[UserModel, Depends(require_roles(UserRole.SUPER_ADMIN))]
PageParamsDep = Annotated[PageParams, Depends(get_page_params)]


@router.get(
    "/team",
    response_model=list[TeamMember],
    summary="List active members of Timu ya Kua Kidijitali (public)",
)
async def list_public_team(service: ServiceDep) -> list[TeamMember]:
    return await service.list_public()


@router.get(
    "/admin/team",
    response_model=PaginatedResponse[TeamMember],
    summary="List all team members including inactive (super admin)",
)
async def list_admin_team(
    params: PageParamsDep,
    actor: SuperAdminDep,
    service: ServiceDep,
    search: Annotated[str | None, Query(max_length=200)] = None,
    active: Annotated[bool | None, Query()] = None,
) -> PaginatedResponse[TeamMember]:
    return await service.list_admin(actor, params=params, search=search, active=active)


@router.post(
    "/admin/team",
    response_model=TeamMember,
    status_code=status.HTTP_201_CREATED,
    summary="Add a member to Timu ya Kua Kidijitali (super admin)",
)
async def create_team_member(
    payload: CreateTeamMemberRequest,
    actor: SuperAdminDep,
    service: ServiceDep,
) -> TeamMember:
    return await service.create(actor, payload)


@router.patch(
    "/admin/team/{id}",
    response_model=TeamMember,
    summary="Update a team member (super admin)",
)
async def update_team_member(
    id: uuid.UUID,
    payload: UpdateTeamMemberRequest,
    actor: SuperAdminDep,
    service: ServiceDep,
) -> TeamMember:
    return await service.update(actor, id, payload)


@router.delete(
    "/admin/team/{id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove a team member (super admin)",
)
async def delete_team_member(
    id: uuid.UUID,
    actor: SuperAdminDep,
    service: ServiceDep,
) -> None:
    await service.delete(actor, id)
