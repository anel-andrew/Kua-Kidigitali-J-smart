from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from fastapi import status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.errors import AppError, ErrorCode
from app.core.pagination import PageParams, PaginatedResponse, paginate
from app.core.permissions import ActorProtocol, UserRole, ensure_active_user
from app.core.security import (
    create_access_token,
    generate_opaque_token,
    hash_password,
    hash_token,
    normalize_email,
    verify_password,
)
from app.database.base import utc_now
from app.modules.auth.models import User as UserModel
from app.modules.auth.permissions import (
    require_role,
    require_self_access,
    require_super_admin,
    validate_admin_user_mutation,
)
from app.modules.auth.repository import SessionRepository, UserRepository
from app.modules.auth.schemas import (
    AuthResponse,
    CreateUserRequest,
    RegisterRequest,
    UpdateMeRequest,
    UpdateUserRequest,
    User,
)


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        from datetime import UTC

        return dt.replace(tzinfo=UTC)
    return dt


@dataclass(slots=True)
class IssuedAuthBundle:
    """Service result carrying the DTO plus cookie tokens for the HTTP boundary."""

    auth_response: AuthResponse
    refresh_token: str
    csrf_token: str


class AuthService:
    def __init__(self, db: AsyncSession, settings: Settings | None = None) -> None:
        self.db = db
        self.settings = settings or get_settings()
        self.users = UserRepository(db)
        self.sessions = SessionRepository(db)

    async def register_learner(self, data: RegisterRequest) -> User:
        """Self-registration creates `learner` accounts only (SECURITY.md §1)."""
        email = normalize_email(data.email)
        existing = await self.users.get_by_email(email)
        if existing is not None:
            raise AppError(
                status_code=status.HTTP_409_CONFLICT,
                code=ErrorCode.EMAIL_ALREADY_EXISTS,
                message="An account with this email already exists.",
                field_errors={"email": "Email is already registered."},
            )

        pwd_hash = hash_password(data.password)
        try:
            user = await self.users.create(
                name=data.name,
                email=email,
                password_hash=pwd_hash,
                role=UserRole.LEARNER,
                active=True,
                interests=[],
            )
        except IntegrityError as exc:
            await self.db.rollback()
            raise AppError(
                status_code=status.HTTP_409_CONFLICT,
                code=ErrorCode.EMAIL_ALREADY_EXISTS,
                message="An account with this email already exists.",
                field_errors={"email": "Email is already registered."},
            ) from exc

        return User.model_validate(user)

    async def authenticate(self, email: str, password: str) -> IssuedAuthBundle:
        """Verify credentials in constant work and issue short-lived access + revocable refresh."""
        normalized = normalize_email(email)
        user = await self.users.get_by_email(normalized)

        # Always run Argon2 verification (uses dummy hash if user or password_hash is absent)
        password_ok = verify_password(password, user.password_hash if user else None)

        if user is None or not password_ok or not user.active:
            raise AppError(
                status_code=status.HTTP_401_UNAUTHORIZED,
                code=ErrorCode.INVALID_CREDENTIALS,
                message="Invalid email or password.",
            )

        return await self._issue_session_bundle(user)

    async def refresh_session(self, raw_refresh_token: str | None) -> IssuedAuthBundle:
        """Rotate refresh token; reject missing, expired, revoked, or replayed tokens."""
        if not raw_refresh_token:
            raise AppError(
                status_code=status.HTTP_401_UNAUTHORIZED,
                code=ErrorCode.UNAUTHENTICATED,
                message="Refresh token required.",
            )

        token_digest = hash_token(raw_refresh_token)
        session_row = await self.sessions.get_by_token_hash_for_update(token_digest)
        if session_row is None:
            raise AppError(
                status_code=status.HTTP_401_UNAUTHORIZED,
                code=ErrorCode.UNAUTHENTICATED,
                message="Invalid or expired refresh session.",
            )

        now = utc_now()

        # Replay detection: if a rotated or revoked refresh token is presented again, revoke the
        # user's whole session family (incl. access tokens of rotated sessions) and commit
        # before rejecting.
        if session_row.revoked_at is not None:
            await self.sessions.revoke_session_family_for_user(session_row.user_id, revoked_at=now)
            await self.db.commit()
            raise AppError(
                status_code=status.HTTP_401_UNAUTHORIZED,
                code=ErrorCode.UNAUTHENTICATED,
                message="Refresh session has been revoked.",
            )

        if _as_utc(session_row.expires_at) <= now:
            await self.sessions.revoke(session_row, revoked_at=now)
            await self.db.commit()
            raise AppError(
                status_code=status.HTTP_401_UNAUTHORIZED,
                code=ErrorCode.UNAUTHENTICATED,
                message="Refresh session has expired.",
            )

        user = await self.users.get_by_id(session_row.user_id)
        if user is None or not user.active:
            await self.sessions.revoke_all_active_for_user(session_row.user_id, revoked_at=now)
            await self.db.commit()
            raise AppError(
                status_code=status.HTTP_401_UNAUTHORIZED,
                code=ErrorCode.UNAUTHENTICATED,
                message="User account is inactive or unavailable.",
            )

        new_refresh_token = generate_opaque_token()
        new_csrf_token = generate_opaque_token()
        new_session = await self.sessions.create(
            user_id=user.id,
            token_hash=hash_token(new_refresh_token),
            expires_at=now + timedelta(days=self.settings.refresh_token_expire_days),
        )
        await self.sessions.revoke(
            session_row,
            revoked_at=now,
            replaced_by_session_id=new_session.id,
        )

        access_token, expires_in = create_access_token(
            user_id=user.id,
            role=user.role.value,
            session_id=new_session.id,
            settings=self.settings,
        )
        return IssuedAuthBundle(
            auth_response=AuthResponse(
                access_token=access_token,
                expires_in=expires_in,
                user=User.model_validate(user),
            ),
            refresh_token=new_refresh_token,
            csrf_token=new_csrf_token,
        )

    async def revoke_session(
        self,
        actor: ActorProtocol,
        *,
        session_id: uuid.UUID | None = None,
        raw_refresh_token: str | None = None,
    ) -> None:
        """Revoke the active session on logout."""
        ensure_active_user(actor)
        now = utc_now()

        if session_id is not None:
            session_row = await self.sessions.get_by_id(session_id)
            if (
                session_row is not None
                and session_row.user_id == actor.id
                and session_row.revoked_at is None
            ):
                await self.sessions.revoke(session_row, revoked_at=now)

        if raw_refresh_token:
            cookie_session = await self.sessions.get_by_token_hash_for_update(
                hash_token(raw_refresh_token)
            )
            if (
                cookie_session is not None
                and cookie_session.user_id == actor.id
                and cookie_session.revoked_at is None
            ):
                await self.sessions.revoke(cookie_session, revoked_at=now)

    async def get_me(self, actor: UserModel) -> User:
        ensure_active_user(actor)
        return User.model_validate(actor)

    async def update_me(self, actor: UserModel, data: UpdateMeRequest) -> User:
        require_self_access(actor, actor.id)
        if data.name is not None:
            actor.name = data.name
        if data.interests is not None:
            actor.interests = list(data.interests)
        await self.db.flush()
        await self.db.refresh(actor)
        return User.model_validate(actor)

    async def list_users(
        self,
        actor: ActorProtocol,
        *,
        params: PageParams,
        search: str | None = None,
    ) -> PaginatedResponse[User]:
        require_super_admin(actor)
        rows, total = await self.users.list_paginated(params=params, search=search)
        return paginate([User.model_validate(row) for row in rows], total=total, params=params)

    async def create_user(self, actor: ActorProtocol, data: CreateUserRequest) -> User:
        """Super-admin user creation (`POST /users`), including tutor provisioning."""
        require_super_admin(actor)
        email = normalize_email(data.email)
        existing = await self.users.get_by_email(email)
        if existing is not None:
            raise AppError(
                status_code=status.HTTP_409_CONFLICT,
                code=ErrorCode.EMAIL_ALREADY_EXISTS,
                message="An account with this email already exists.",
                field_errors={"email": "Email is already registered."},
            )

        pwd_hash = hash_password(data.password) if data.password is not None else None
        try:
            user = await self.users.create(
                name=data.name,
                email=email,
                password_hash=pwd_hash,
                role=data.role,
                active=True,
                interests=[],
            )
        except IntegrityError as exc:
            await self.db.rollback()
            raise AppError(
                status_code=status.HTTP_409_CONFLICT,
                code=ErrorCode.EMAIL_ALREADY_EXISTS,
                message="An account with this email already exists.",
                field_errors={"email": "Email is already registered."},
            ) from exc

        return User.model_validate(user)

    async def create_tutor(self, actor: ActorProtocol, data: CreateUserRequest) -> User:
        """Convenience entrypoint aligned with Blueprint v4 `create_tutor`."""
        require_role(actor, (UserRole.SUPER_ADMIN,))
        if data.role != UserRole.TUTOR:
            raise AppError(
                status_code=status.HTTP_400_BAD_REQUEST,
                code=ErrorCode.INVALID_OPERATION,
                message="Expected role 'tutor'.",
            )
        return await self.create_user(actor, data)

    async def update_user(
        self,
        actor: ActorProtocol,
        *,
        user_id: uuid.UUID,
        data: UpdateUserRequest,
    ) -> User:
        validate_admin_user_mutation(
            actor,
            target_user_id=user_id,
            new_role=data.role,
            new_active=data.active,
        )
        target = await self.users.get_by_id(user_id)
        if target is None:
            raise AppError(
                status_code=status.HTTP_404_NOT_FOUND,
                code=ErrorCode.NOT_FOUND,
                message="User not found.",
            )

        if data.name is not None:
            target.name = data.name
        if data.role is not None:
            target.role = data.role
        if data.active is not None:
            target.active = data.active
            if not data.active:
                await self.sessions.revoke_all_active_for_user(target.id)

        await self.db.flush()
        await self.db.refresh(target)
        return User.model_validate(target)

    async def _issue_session_bundle(self, user: UserModel) -> IssuedAuthBundle:
        now = utc_now()
        refresh_token = generate_opaque_token()
        csrf_token = generate_opaque_token()
        session_row = await self.sessions.create(
            user_id=user.id,
            token_hash=hash_token(refresh_token),
            expires_at=now + timedelta(days=self.settings.refresh_token_expire_days),
        )
        access_token, expires_in = create_access_token(
            user_id=user.id,
            role=user.role.value,
            session_id=session_row.id,
            settings=self.settings,
        )
        return IssuedAuthBundle(
            auth_response=AuthResponse(
                access_token=access_token,
                expires_in=expires_in,
                user=User.model_validate(user),
            ),
            refresh_token=refresh_token,
            csrf_token=csrf_token,
        )
