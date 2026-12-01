from __future__ import annotations

import uuid
from collections.abc import Callable, Collection
from enum import StrEnum
from typing import Annotated, Protocol

from fastapi import Depends, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import Settings, get_settings
from app.core.errors import AppError, ErrorCode
from app.core.security import decode_access_token
from app.database.session import DbSession


class UserRole(StrEnum):
    SUPER_ADMIN = "super_admin"
    TUTOR = "tutor"
    LEARNER = "learner"


class ActorProtocol(Protocol):
    id: uuid.UUID
    role: UserRole
    active: bool


_bearer_scheme = HTTPBearer(auto_error=False)


class AuthenticatedSession:
    """Resolved authenticated actor and optional backing refresh session ID."""

    def __init__(self, user: AnyUser, session_id: uuid.UUID | None) -> None:
        self.user = user
        self.session_id = session_id


# Type alias resolved lazily against `app.modules.auth.models.User` to avoid circular imports.
AnyUser = ActorProtocol


def ensure_active_user(actor: ActorProtocol) -> None:
    """Reject inactive accounts on every authenticated request (SECURITY.md §1)."""
    if not actor.active:
        raise AppError(
            status_code=status.HTTP_403_FORBIDDEN,
            code=ErrorCode.ACCOUNT_INACTIVE,
            message="User account is inactive.",
        )


def ensure_roles(actor: ActorProtocol, allowed_roles: Collection[UserRole]) -> None:
    """Enforce role membership before any service read or mutation."""
    ensure_active_user(actor)
    if actor.role not in allowed_roles:
        raise AppError(
            status_code=status.HTTP_403_FORBIDDEN,
            code=ErrorCode.FORBIDDEN,
            message="Insufficient permissions for this action.",
        )


def ensure_owner_or_admin(actor: ActorProtocol, owner_id: uuid.UUID) -> None:
    """Allow `super_admin` or the exact owner of the record; deny everyone else."""
    ensure_active_user(actor)
    if actor.role == UserRole.SUPER_ADMIN:
        return
    if actor.id != owner_id:
        raise AppError(
            status_code=status.HTTP_403_FORBIDDEN,
            code=ErrorCode.FORBIDDEN,
            message="You do not have permission to access this resource.",
        )


def ensure_tutor_scope(
    actor: ActorProtocol,
    *,
    assigned_tutor_ids: Collection[uuid.UUID],
) -> None:
    """Allow `super_admin` or a `tutor` explicitly assigned to the course (`course_tutors`)."""
    ensure_active_user(actor)
    if actor.role == UserRole.SUPER_ADMIN:
        return
    if actor.role == UserRole.TUTOR and actor.id in assigned_tutor_ids:
        return
    raise AppError(
        status_code=status.HTTP_403_FORBIDDEN,
        code=ErrorCode.FORBIDDEN,
        message="You are not assigned to this course.",
    )


def ensure_entitled(
    actor: ActorProtocol,
    *,
    is_enrolled: bool,
    assigned_tutor_ids: Collection[uuid.UUID] = (),
) -> None:
    """Check version entitlement (`super_admin`, assigned `tutor`, or enrolled `learner`)."""
    ensure_active_user(actor)
    if actor.role == UserRole.SUPER_ADMIN:
        return
    if actor.role == UserRole.TUTOR and actor.id in assigned_tutor_ids:
        return
    if actor.role == UserRole.LEARNER and is_enrolled:
        return
    raise AppError(
        status_code=status.HTTP_403_FORBIDDEN,
        code=ErrorCode.FORBIDDEN,
        message="You are not entitled to access this course version.",
    )


def ensure_unit_unlocked(
    actor: ActorProtocol,
    *,
    is_enrolled: bool,
    is_unlocked: bool,
    assigned_tutor_ids: Collection[uuid.UUID] = (),
) -> None:
    """Check both version entitlement AND sequential unit unlock before serving unit content."""
    ensure_entitled(
        actor,
        is_enrolled=is_enrolled,
        assigned_tutor_ids=assigned_tutor_ids,
    )
    if actor.role == UserRole.LEARNER and not is_unlocked:
        raise AppError(
            status_code=status.HTTP_403_FORBIDDEN,
            code=ErrorCode.FORBIDDEN,
            message="This unit is locked until previous required units are completed.",
        )


async def get_authenticated_session(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
    db: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthenticatedSession:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AppError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code=ErrorCode.UNAUTHENTICATED,
            message="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_access_token(credentials.credentials, settings=settings)
    try:
        user_id = uuid.UUID(str(payload["sub"]))
        sid_raw = payload.get("sid")
        session_id = uuid.UUID(str(sid_raw)) if sid_raw else None
    except ValueError as exc:
        raise AppError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code=ErrorCode.UNAUTHENTICATED,
            message="Invalid access token subject.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    from app.modules.auth.models import Session, User

    user = await db.get(User, user_id)
    if user is None:
        raise AppError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code=ErrorCode.UNAUTHENTICATED,
            message="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if session_id is not None:
        session_row = await db.get(Session, session_id)
        if (
            session_row is None
            or session_row.user_id != user.id
            or (session_row.revoked_at is not None and session_row.replaced_by_session_id is None)
        ):
            raise AppError(
                status_code=status.HTTP_401_UNAUTHORIZED,
                code=ErrorCode.UNAUTHENTICATED,
                message="Session has been revoked.",
                headers={"WWW-Authenticate": "Bearer"},
            )

    ensure_active_user(user)
    return AuthenticatedSession(user=user, session_id=session_id)


async def get_current_user(
    auth: Annotated[AuthenticatedSession, Depends(get_authenticated_session)],
) -> AnyUser:
    return auth.user


def require_roles(*roles: UserRole) -> Callable[..., AnyUser]:
    allowed = frozenset(roles)

    async def _dependency(
        actor: Annotated[AnyUser, Depends(get_current_user)],
    ) -> AnyUser:
        ensure_roles(actor, allowed)
        return actor

    return _dependency


async def get_optional_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
    db: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> AnyUser | None:
    """Resolve the caller if a bearer token is sent; anonymous callers get None.

    A token that is sent but invalid is still rejected with 401.
    """
    if credentials is None:
        return None
    auth = await get_authenticated_session(credentials, db, settings)
    return auth.user
