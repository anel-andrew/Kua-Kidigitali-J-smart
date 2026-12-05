from __future__ import annotations

import uuid
from collections.abc import Sequence

from fastapi import status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError, ErrorCode
from app.core.pagination import PageParams, PaginatedResponse, paginate
from app.core.permissions import ActorProtocol, UserRole, ensure_roles
from app.integrations.storage.local import ObjectStorage
from app.modules.auth.models import User as UserModel
from app.modules.files.models import FilePurpose
from app.modules.files.service import FileService
from app.modules.team.models import TeamMember
from app.modules.team.schemas import (
    CreateTeamMemberRequest,
    UpdateTeamMemberRequest,
)
from app.modules.team.schemas import TeamMember as TeamMemberDTO


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class TeamService:
    def __init__(self, db: AsyncSession, settings: Settings, storage: ObjectStorage) -> None:
        self.db = db
        self.files = FileService(db, settings, storage)

    async def _to_dtos(self, rows: Sequence[TeamMember]) -> list[TeamMemberDTO]:
        photo_urls = await self.files.thumbnail_urls(
            row.photo_file_id for row in rows if row.photo_file_id is not None
        )
        return [
            TeamMemberDTO(
                id=row.id,
                name=row.name,
                title=row.title,
                bio=row.bio,
                photo_file_id=row.photo_file_id,
                photo_url=photo_urls.get(row.photo_file_id) if row.photo_file_id else None,
                user_id=row.user_id,
                position=row.position,
                active=row.active,
                created_at=row.created_at,
                updated_at=row.updated_at,
            )
            for row in rows
        ]

    async def list_public(self) -> list[TeamMemberDTO]:
        """Active members of Timu ya Kua Kidijitali ordered by display position."""
        rows = (
            (
                await self.db.execute(
                    select(TeamMember)
                    .where(TeamMember.active.is_(True))
                    .order_by(TeamMember.position.asc(), TeamMember.name.asc(), TeamMember.id.asc())
                )
            )
            .scalars()
            .all()
        )
        return await self._to_dtos(rows)

    async def list_admin(
        self,
        actor: ActorProtocol,
        *,
        params: PageParams,
        search: str | None = None,
        active: bool | None = None,
    ) -> PaginatedResponse[TeamMemberDTO]:
        ensure_roles(actor, (UserRole.SUPER_ADMIN,))
        base = select(TeamMember)
        if active is not None:
            base = base.where(TeamMember.active.is_(active))
        if search and search.strip():
            pattern = f"%{_escape_like(search.strip())}%"
            base = base.where(
                or_(
                    TeamMember.name.ilike(pattern, escape="\\"),
                    TeamMember.title.ilike(pattern, escape="\\"),
                )
            )
        total = int(await self.db.scalar(select(func.count()).select_from(base.subquery())) or 0)
        rows = (
            (
                await self.db.execute(
                    base.order_by(
                        TeamMember.position.asc(), TeamMember.name.asc(), TeamMember.id.asc()
                    )
                    .offset(params.offset)
                    .limit(params.page_size)
                )
            )
            .scalars()
            .all()
        )
        return paginate(await self._to_dtos(rows), total=total, params=params)

    async def _validate_links(
        self,
        actor: ActorProtocol,
        *,
        photo_file_id: uuid.UUID | None,
        user_id: uuid.UUID | None,
    ) -> None:
        if photo_file_id is not None:
            await self.files.get_attachable(
                actor,
                photo_file_id,
                purpose=FilePurpose.THUMBNAIL,
                field="photo_file_id",
            )
        if user_id is not None:
            user = await self.db.get(UserModel, user_id)
            if user is None:
                raise AppError(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    code=ErrorCode.VALIDATION_ERROR,
                    message="Linked user not found.",
                    field_errors={"user_id": "Unknown user."},
                )

    async def create(self, actor: ActorProtocol, data: CreateTeamMemberRequest) -> TeamMemberDTO:
        ensure_roles(actor, (UserRole.SUPER_ADMIN,))
        await self._validate_links(actor, photo_file_id=data.photo_file_id, user_id=data.user_id)
        position = data.position
        if position is None:
            max_pos = await self.db.scalar(select(func.max(TeamMember.position)))
            position = (max_pos or 0) + 1

        member = TeamMember(
            name=data.name,
            title=data.title,
            bio=data.bio,
            photo_file_id=data.photo_file_id,
            user_id=data.user_id,
            position=position,
            active=data.active,
        )
        self.db.add(member)
        try:
            await self.db.flush()
        except IntegrityError as exc:
            await self.db.rollback()
            raise AppError(
                status_code=status.HTTP_409_CONFLICT,
                code=ErrorCode.CONFLICT,
                message="This user is already linked to another team member.",
                field_errors={"user_id": "User already linked to a team member."},
            ) from exc
        await self.db.refresh(member)
        return (await self._to_dtos([member]))[0]

    async def _get_or_404(self, member_id: uuid.UUID) -> TeamMember:
        member = await self.db.get(TeamMember, member_id)
        if member is None:
            raise AppError(
                status_code=status.HTTP_404_NOT_FOUND,
                code=ErrorCode.NOT_FOUND,
                message="Team member not found.",
            )
        return member

    async def update(
        self, actor: ActorProtocol, member_id: uuid.UUID, data: UpdateTeamMemberRequest
    ) -> TeamMemberDTO:
        ensure_roles(actor, (UserRole.SUPER_ADMIN,))
        member = await self._get_or_404(member_id)
        fields = data.model_fields_set
        null_required = {
            name
            for name in ("name", "title", "position", "active")
            if name in fields and getattr(data, name) is None
        }
        if null_required:
            raise AppError(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                code=ErrorCode.VALIDATION_ERROR,
                message="Validation failed.",
                field_errors={name: "This field cannot be null." for name in null_required},
            )
        await self._validate_links(
            actor,
            photo_file_id=data.photo_file_id if "photo_file_id" in fields else None,
            user_id=data.user_id if "user_id" in fields else None,
        )
        for name in fields:
            setattr(member, name, getattr(data, name))
        try:
            await self.db.flush()
        except IntegrityError as exc:
            await self.db.rollback()
            raise AppError(
                status_code=status.HTTP_409_CONFLICT,
                code=ErrorCode.CONFLICT,
                message="This user is already linked to another team member.",
                field_errors={"user_id": "User already linked to a team member."},
            ) from exc
        await self.db.refresh(member)
        return (await self._to_dtos([member]))[0]

    async def delete(self, actor: ActorProtocol, member_id: uuid.UUID) -> None:
        ensure_roles(actor, (UserRole.SUPER_ADMIN,))
        member = await self._get_or_404(member_id)
        await self.db.delete(member)
        await self.db.flush()
