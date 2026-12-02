from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from app.modules.auth.router import auth_router, me_router, users_router


class HealthResponse(BaseModel):
    status: str = "ok"


api_v1_router = APIRouter()


@api_v1_router.get(
    "/health",
    response_model=HealthResponse,
    tags=["system"],
    summary="API v1 health check",
)
async def health_check_v1() -> HealthResponse:
    return HealthResponse(status="ok")


api_v1_router.include_router(auth_router)
api_v1_router.include_router(me_router)
api_v1_router.include_router(users_router)
