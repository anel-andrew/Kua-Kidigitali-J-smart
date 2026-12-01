from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from app.core.config import Settings, get_settings
from app.core.permissions import get_current_user
from app.database.session import DbSession
from app.integrations.storage.local import StorageDep
from app.modules.auth.models import User as UserModel
from app.modules.content.schemas import (
    CreateResourceRequest,
    CreateToolRequest,
    CreateUnitRequest,
    Resource,
    Tool,
    Unit,
    UnitToolsRequest,
    UpdateResourceRequest,
    UpdateToolRequest,
    UpdateUnitRequest,
)
from app.modules.content.service import ContentService

router = APIRouter(tags=["content"])


def get_content_service(
    db: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
    storage: StorageDep,
) -> ContentService:
    return ContentService(db, settings, storage)


ContentServiceDep = Annotated[ContentService, Depends(get_content_service)]
CurrentUserDep = Annotated[UserModel, Depends(get_current_user)]
_NO_CONTENT = status.HTTP_204_NO_CONTENT


# ---------------------------------------------------------------------- units


@router.get(
    "/versions/{id}/units",
    response_model=list[Unit],
    summary="Units of a version, with lock/completion state for learners",
)
async def list_units(
    id: uuid.UUID, actor: CurrentUserDep, service: ContentServiceDep
) -> list[Unit]:
    return await service.list_units(actor, id)


@router.post(
    "/versions/{id}/units",
    response_model=Unit,
    status_code=status.HTTP_201_CREATED,
    summary="Add a unit to a version (course staff)",
)
async def create_unit(
    id: uuid.UUID, payload: CreateUnitRequest, actor: CurrentUserDep, service: ContentServiceDep
) -> Unit:
    return await service.create_unit(actor, id, payload)


@router.patch("/units/{id}", response_model=Unit, summary="Edit or move a unit (course staff)")
async def update_unit(
    id: uuid.UUID, payload: UpdateUnitRequest, actor: CurrentUserDep, service: ContentServiceDep
) -> Unit:
    return await service.update_unit(actor, id, payload)


@router.delete(
    "/units/{id}",
    status_code=_NO_CONTENT,
    summary="Delete a unit without learner progress (course staff)",
)
async def delete_unit(id: uuid.UUID, actor: CurrentUserDep, service: ContentServiceDep) -> Response:
    await service.delete_unit(actor, id)
    return Response(status_code=_NO_CONTENT)


# ------------------------------------------------------------------ resources


@router.get(
    "/units/{id}/resources",
    response_model=list[Resource],
    summary="Resources of an unlocked unit (entitled learner or course staff)",
)
async def list_resources(
    id: uuid.UUID, actor: CurrentUserDep, service: ContentServiceDep
) -> list[Resource]:
    return await service.list_resources(actor, id)


@router.post(
    "/units/{id}/resources",
    response_model=Resource,
    status_code=status.HTTP_201_CREATED,
    summary="Add a resource to a unit (course staff)",
)
async def create_resource(
    id: uuid.UUID,
    payload: CreateResourceRequest,
    actor: CurrentUserDep,
    service: ContentServiceDep,
) -> Resource:
    return await service.create_resource(actor, id, payload)


@router.patch("/resources/{id}", response_model=Resource, summary="Edit a resource (course staff)")
async def update_resource(
    id: uuid.UUID,
    payload: UpdateResourceRequest,
    actor: CurrentUserDep,
    service: ContentServiceDep,
) -> Resource:
    return await service.update_resource(actor, id, payload)


@router.delete(
    "/resources/{id}", status_code=_NO_CONTENT, summary="Delete a resource (course staff)"
)
async def delete_resource(
    id: uuid.UUID, actor: CurrentUserDep, service: ContentServiceDep
) -> Response:
    await service.delete_resource(actor, id)
    return Response(status_code=_NO_CONTENT)


# ---------------------------------------------------------------------- tools


@router.get("/tools", response_model=list[Tool], summary="List external tool links")
async def list_tools(actor: CurrentUserDep, service: ContentServiceDep) -> list[Tool]:
    return await service.list_tools(actor)


@router.post(
    "/tools",
    response_model=Tool,
    status_code=status.HTTP_201_CREATED,
    summary="Create an external tool link (staff)",
)
async def create_tool(
    payload: CreateToolRequest, actor: CurrentUserDep, service: ContentServiceDep
) -> Tool:
    return await service.create_tool(actor, payload)


@router.patch("/tools/{id}", response_model=Tool, summary="Edit a tool link (staff)")
async def update_tool(
    id: uuid.UUID, payload: UpdateToolRequest, actor: CurrentUserDep, service: ContentServiceDep
) -> Tool:
    return await service.update_tool(actor, id, payload)


@router.delete("/tools/{id}", status_code=_NO_CONTENT, summary="Delete an unused tool (staff)")
async def delete_tool(id: uuid.UUID, actor: CurrentUserDep, service: ContentServiceDep) -> Response:
    await service.delete_tool(actor, id)
    return Response(status_code=_NO_CONTENT)


@router.get(
    "/units/{id}/tools",
    response_model=list[Tool],
    summary="Tools attached to an unlocked unit",
)
async def list_unit_tools(
    id: uuid.UUID, actor: CurrentUserDep, service: ContentServiceDep
) -> list[Tool]:
    return await service.list_unit_tools(actor, id)


@router.put(
    "/units/{id}/tools",
    response_model=list[Tool],
    summary="Replace the tools attached to a unit (course staff)",
)
async def set_unit_tools(
    id: uuid.UUID, payload: UnitToolsRequest, actor: CurrentUserDep, service: ContentServiceDep
) -> list[Tool]:
    return await service.set_unit_tools(actor, id, payload)
