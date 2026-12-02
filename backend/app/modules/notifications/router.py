from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.pagination import PageParams, PaginatedResponse, get_page_params
from app.core.permissions import get_current_user
from app.database.session import DbSession
from app.modules.auth.models import User as UserModel
from app.modules.notifications.schemas import (
    MarkNotificationRequest,
    Notification,
    TargetedSupportRequest,
    TargetedSupportResponse,
)
from app.modules.notifications.service import NotificationService

router = APIRouter(tags=["notifications"])


def get_notification_service(db: DbSession) -> NotificationService:
    return NotificationService(db)


ServiceDep = Annotated[NotificationService, Depends(get_notification_service)]
CurrentUserDep = Annotated[UserModel, Depends(get_current_user)]
PageParamsDep = Annotated[PageParams, Depends(get_page_params)]


@router.get(
    "/notifications",
    response_model=PaginatedResponse[Notification],
    summary="The caller's notifications, newest first",
)
async def list_notifications(
    params: PageParamsDep,
    actor: CurrentUserDep,
    service: ServiceDep,
    unread_only: Annotated[bool, Query()] = False,
) -> PaginatedResponse[Notification]:
    return await service.list_mine(actor, params=params, unread_only=unread_only)


@router.patch(
    "/notifications/{id}",
    response_model=Notification,
    summary="Mark one of the caller's notifications read or unread",
)
async def mark_notification(
    id: uuid.UUID, payload: MarkNotificationRequest, actor: CurrentUserDep, service: ServiceDep
) -> Notification:
    return await service.mark(actor, id, read=payload.read)


@router.post(
    "/notifications/targeted",
    response_model=TargetedSupportResponse,
    summary="Send a support notice to enrolled learners of a version (course staff)",
)
async def send_targeted(
    payload: TargetedSupportRequest, actor: CurrentUserDep, service: ServiceDep
) -> TargetedSupportResponse:
    return await service.send_targeted(actor, payload)
