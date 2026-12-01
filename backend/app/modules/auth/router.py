from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response, status

from app.core.config import Settings, get_settings
from app.core.pagination import PageParams, PaginatedResponse, get_page_params
from app.core.permissions import (
    AuthenticatedSession,
    UserRole,
    get_authenticated_session,
    get_current_user,
    require_roles,
)
from app.core.security import (
    clear_auth_cookies,
    enforce_auth_rate_limit,
    set_auth_cookies,
    verify_csrf,
)
from app.database.session import DbSession
from app.modules.auth.models import User as UserModel
from app.modules.auth.schemas import (
    AuthResponse,
    CreateUserRequest,
    LoginRequest,
    RegisterRequest,
    UpdateMeRequest,
    UpdateUserRequest,
    User,
)
from app.modules.auth.service import AuthService

auth_router = APIRouter(prefix="/auth", tags=["auth"])
me_router = APIRouter(prefix="/me", tags=["users"])
users_router = APIRouter(prefix="/users", tags=["users"])


def get_auth_service(
    db: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthService:
    return AuthService(db, settings=settings)


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
CurrentUserDep = Annotated[UserModel, Depends(get_current_user)]
SuperAdminDep = Annotated[UserModel, Depends(require_roles(UserRole.SUPER_ADMIN))]
AuthSessionDep = Annotated[AuthenticatedSession, Depends(get_authenticated_session)]
PageParamsDep = Annotated[PageParams, Depends(get_page_params)]


@auth_router.post(
    "/register",
    response_model=User,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_auth_rate_limit)],
    summary="Self-register a new learner account",
)
async def register(
    payload: RegisterRequest,
    service: AuthServiceDep,
) -> User:
    return await service.register_learner(payload)


@auth_router.post(
    "/login",
    response_model=AuthResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(enforce_auth_rate_limit)],
    summary="Authenticate and issue access token + HttpOnly refresh cookie",
)
async def login(
    payload: LoginRequest,
    response: Response,
    service: AuthServiceDep,
    settings: SettingsDep,
) -> AuthResponse:
    bundle = await service.authenticate(payload.email, payload.password)
    set_auth_cookies(
        response,
        refresh_token=bundle.refresh_token,
        csrf_token=bundle.csrf_token,
        settings=settings,
    )
    return bundle.auth_response


@auth_router.post(
    "/refresh",
    response_model=AuthResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(enforce_auth_rate_limit)],
    summary="Rotate refresh session cookie and issue a fresh access token",
)
async def refresh(
    request: Request,
    response: Response,
    service: AuthServiceDep,
    settings: SettingsDep,
) -> AuthResponse:
    raw_refresh_token = request.cookies.get(settings.refresh_cookie_name)
    # Check missing cookie first (401), then verify CSRF double-submit token (403).
    if not raw_refresh_token:
        await service.refresh_session(None)
    verify_csrf(request, settings=settings)
    bundle = await service.refresh_session(raw_refresh_token)
    set_auth_cookies(
        response,
        refresh_token=bundle.refresh_token,
        csrf_token=bundle.csrf_token,
        settings=settings,
    )
    return bundle.auth_response


@auth_router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoke current refresh session and clear cookies",
)
async def logout(
    request: Request,
    auth: AuthSessionDep,
    service: AuthServiceDep,
    settings: SettingsDep,
) -> Response:
    raw_refresh_token = request.cookies.get(settings.refresh_cookie_name)
    await service.revoke_session(
        auth.user,
        session_id=auth.session_id,
        raw_refresh_token=raw_refresh_token,
    )
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    clear_auth_cookies(response, settings=settings)
    return response


@me_router.get(
    "",
    response_model=User,
    status_code=status.HTTP_200_OK,
    summary="Get authenticated user's profile",
)
async def get_me(
    actor: CurrentUserDep,
    service: AuthServiceDep,
) -> User:
    return await service.get_me(actor)


@me_router.patch(
    "",
    response_model=User,
    status_code=status.HTTP_200_OK,
    summary="Update authenticated user's own name and interests",
)
async def patch_me(
    payload: UpdateMeRequest,
    actor: CurrentUserDep,
    service: AuthServiceDep,
) -> User:
    return await service.update_me(actor, payload)


@users_router.get(
    "",
    response_model=PaginatedResponse[User],
    status_code=status.HTTP_200_OK,
    summary="List platform users (super_admin only)",
)
async def list_users(
    params: PageParamsDep,
    actor: SuperAdminDep,
    service: AuthServiceDep,
    search: Annotated[
        str | None,
        Query(max_length=200, description="Search by name or email"),
    ] = None,
) -> PaginatedResponse[User]:
    return await service.list_users(actor, params=params, search=search)


@users_router.post(
    "",
    response_model=User,
    status_code=status.HTTP_201_CREATED,
    summary="Create a user such as a tutor (super_admin only)",
)
async def create_user(
    payload: CreateUserRequest,
    actor: SuperAdminDep,
    service: AuthServiceDep,
) -> User:
    return await service.create_user(actor, payload)


@users_router.patch(
    "/{id}",
    response_model=User,
    status_code=status.HTTP_200_OK,
    summary="Update user name, role, or active status (super_admin only)",
)
async def patch_user(
    id: uuid.UUID,
    payload: UpdateUserRequest,
    actor: SuperAdminDep,
    service: AuthServiceDep,
) -> User:
    return await service.update_user(actor, user_id=id, data=payload)
