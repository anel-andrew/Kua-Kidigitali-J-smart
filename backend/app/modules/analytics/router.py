from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.config import Settings, get_settings
from app.core.pagination import PageParams, PaginatedResponse, get_page_params
from app.core.permissions import get_current_user
from app.database.session import DbSession
from app.modules.analytics.schemas import (
    LearnerDetail,
    Overview,
    Revenue,
    RosterEntry,
    VersionAnalytics,
)
from app.modules.analytics.service import AnalyticsService
from app.modules.auth.models import User as UserModel

router = APIRouter(tags=["analytics"])


def get_analytics_service(
    db: DbSession, settings: Annotated[Settings, Depends(get_settings)]
) -> AnalyticsService:
    return AnalyticsService(db, settings)


ServiceDep = Annotated[AnalyticsService, Depends(get_analytics_service)]
CurrentUserDep = Annotated[UserModel, Depends(get_current_user)]
PageParamsDep = Annotated[PageParams, Depends(get_page_params)]
FromQuery = Annotated[datetime | None, Query(alias="from", description="UTC window start")]
ToQuery = Annotated[datetime | None, Query(alias="to", description="UTC window end")]


@router.get(
    "/analytics/overview",
    response_model=Overview,
    summary="Dashboard numbers (super admin: platform; tutor: assigned courses)",
)
async def overview(
    actor: CurrentUserDep,
    service: ServiceDep,
    start: FromQuery = None,
    end: ToQuery = None,
) -> Overview:
    return await service.overview(actor, start=start, end=end)


@router.get(
    "/versions/{id}/analytics",
    response_model=VersionAnalytics,
    summary="Per-version learning analytics (course staff)",
)
async def version_analytics(
    id: uuid.UUID, actor: CurrentUserDep, service: ServiceDep
) -> VersionAnalytics:
    return await service.version_analytics(actor, id)


@router.get(
    "/versions/{id}/learners",
    response_model=PaginatedResponse[RosterEntry],
    tags=["enrollment"],
    summary="Learners enrolled in a version, with progress and grade (course staff)",
)
async def list_learners(
    id: uuid.UUID, params: PageParamsDep, actor: CurrentUserDep, service: ServiceDep
) -> PaginatedResponse[RosterEntry]:
    return await service.list_learners(actor, id, params=params)


@router.get(
    "/versions/{id}/learners/{learner_id}",
    response_model=LearnerDetail,
    tags=["enrollment"],
    summary="One learner's units and attempts in a version (course staff)",
)
async def learner_detail(
    id: uuid.UUID, learner_id: uuid.UUID, actor: CurrentUserDep, service: ServiceDep
) -> LearnerDetail:
    return await service.learner_detail(actor, id, learner_id)


@router.get("/analytics/revenue", response_model=Revenue, summary="Revenue (super admin only)")
async def revenue(
    actor: CurrentUserDep,
    service: ServiceDep,
    start: FromQuery = None,
    end: ToQuery = None,
) -> Revenue:
    return await service.revenue(actor, start=start, end=end)
