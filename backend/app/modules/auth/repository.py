from __future__ import annotations

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy import Select, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pagination import PageParams
from app.core.permissions import UserRole
from app.database.base import utc_now
from app.modules.auth.models import Session, User


class UserRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        return await self.db.get(User, user_id)

    async def get_by_email(self, normalized_email: str) -> User | None:
        stmt = select(User).where(User.email == normalized_email)
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def create(
        self,
        *,
        name: str,
        email: str,
        password_hash: str | None,
        role: UserRole,
        active: bool = True,
        interests: list[str] | None = None,
    ) -> User:
        user = User(
            name=name,
            email=email,
            password_hash=password_hash,
            role=role,
            active=active,
            interests=list(interests) if interests else [],
        )
        self.db.add(user)
        await self.db.flush()
        await self.db.refresh(user)
        return user

    async def list_paginated(
        self,
        *,
        params: PageParams,
        search: str | None = None,
    ) -> tuple[list[User], int]:
        base_stmt: Select[tuple[User]] = select(User)
        count_stmt = select(func.count()).select_from(User)

        if search and search.strip():
            escaped = search.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            pattern = f"%{escaped}%"
            predicate = sa.or_(
                User.name.ilike(pattern, escape="\\"),
                User.email.ilike(pattern, escape="\\"),
            )
            base_stmt = base_stmt.where(predicate)
            count_stmt = count_stmt.where(predicate)

        total_result = await self.db.execute(count_stmt)
        total = int(total_result.scalar_one())

        rows_stmt = (
            base_stmt.order_by(User.created_at.desc(), User.id.asc())
            .offset(params.offset)
            .limit(params.page_size)
        )
        rows_result = await self.db.execute(rows_stmt)
        users = list(rows_result.scalars().all())
        return users, total


class SessionRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def create(
        self,
        *,
        user_id: uuid.UUID,
        token_hash: str,
        expires_at: datetime,
    ) -> Session:
        session_row = Session(
            user_id=user_id,
            token_hash=token_hash,
            expires_at=expires_at,
        )
        self.db.add(session_row)
        await self.db.flush()
        return session_row

    async def get_by_token_hash_for_update(self, token_hash: str) -> Session | None:
        stmt = select(Session).where(Session.token_hash == token_hash).with_for_update()
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_id(self, session_id: uuid.UUID) -> Session | None:
        return await self.db.get(Session, session_id)

    async def revoke(
        self,
        session_row: Session,
        *,
        revoked_at: datetime | None = None,
        replaced_by_session_id: uuid.UUID | None = None,
    ) -> None:
        session_row.revoked_at = revoked_at or utc_now()
        if replaced_by_session_id is not None:
            session_row.replaced_by_session_id = replaced_by_session_id
        await self.db.flush()

    async def revoke_session_family_for_user(
        self,
        user_id: uuid.UUID,
        *,
        revoked_at: datetime | None = None,
    ) -> None:
        """Hard-revoke every session of the user, including rotated ones.

        Access tokens bound to a rotated session stay valid while `replaced_by_session_id` is
        set; clearing it makes them invalid too. Used on refresh-token replay (theft signal).
        """
        now = revoked_at or utc_now()
        stmt = (
            update(Session)
            .where(Session.user_id == user_id)
            .values(
                revoked_at=func.coalesce(Session.revoked_at, now),
                replaced_by_session_id=None,
            )
        )
        await self.db.execute(stmt)
        await self.db.flush()

    async def revoke_all_active_for_user(
        self,
        user_id: uuid.UUID,
        *,
        revoked_at: datetime | None = None,
    ) -> None:
        now = revoked_at or utc_now()
        stmt = (
            update(Session)
            .where(Session.user_id == user_id, Session.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        await self.db.execute(stmt)
        await self.db.flush()
