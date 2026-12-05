from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from app.modules.ai.router import router as ai_router
from app.modules.analytics.router import router as analytics_router
from app.modules.assessments.router import router as assessments_router
from app.modules.auth.router import auth_router, me_router, users_router
from app.modules.certificates.router import router as certificates_router
from app.modules.content.router import router as content_router
from app.modules.courses.router import router as courses_router
from app.modules.files.router import router as files_router
from app.modules.grading.router import router as grading_router
from app.modules.notifications.router import router as notifications_router
from app.modules.payments.router import router as payments_router
from app.modules.progress.router import router as progress_router
from app.modules.submissions.router import router as submissions_router
from app.modules.team.router import router as team_router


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
api_v1_router.include_router(courses_router)
api_v1_router.include_router(content_router)
api_v1_router.include_router(files_router)
api_v1_router.include_router(progress_router)
api_v1_router.include_router(assessments_router)
api_v1_router.include_router(submissions_router)
api_v1_router.include_router(grading_router)
api_v1_router.include_router(notifications_router)
api_v1_router.include_router(payments_router)
api_v1_router.include_router(ai_router)
api_v1_router.include_router(analytics_router)
api_v1_router.include_router(certificates_router)
api_v1_router.include_router(team_router)
