from __future__ import annotations

import uuid
from urllib.parse import urlsplit

from fastapi import status
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError, ErrorCode
from app.core.permissions import ActorProtocol, UserRole, ensure_active_user, ensure_roles
from app.integrations.storage.local import ObjectStorage
from app.modules.assessments.service import delete_unit_assessments
from app.modules.content.models import Resource, ResourceType, Tool, Unit, UnitTool
from app.modules.content.schemas import (
    CreateResourceRequest,
    CreateToolRequest,
    CreateUnitRequest,
    UnitToolsRequest,
    UpdateResourceRequest,
    UpdateToolRequest,
    UpdateUnitRequest,
)
from app.modules.content.schemas import Resource as ResourceDTO
from app.modules.content.schemas import Tool as ToolDTO
from app.modules.content.schemas import Unit as UnitDTO
from app.modules.courses.access import (
    ensure_course_staff,
    ensure_version_editable,
    ensure_version_visible,
    get_enrollment,
    get_version_or_404,
    is_course_staff,
)
from app.modules.courses.models import CourseVersion, VersionStructure
from app.modules.files.models import FilePurpose
from app.modules.files.service import FileService
from app.modules.progress.models import UnitProgress
from app.modules.progress.service import (
    UnitState,
    ensure_unit_content_access,
    load_units,
    owned_unit_ids,
    unit_states,
)

_YOUTUBE_HOSTS = frozenset(
    {
        "youtube.com",
        "www.youtube.com",
        "m.youtube.com",
        "youtu.be",
        "youtube-nocookie.com",
        "www.youtube-nocookie.com",
    }
)
_DRIVE_HOSTS = frozenset({"drive.google.com", "docs.google.com"})
_FILE_TYPES = frozenset({ResourceType.PDF})
_LINK_HOSTS = {ResourceType.YOUTUBE: _YOUTUBE_HOSTS, ResourceType.DRIVE: _DRIVE_HOSTS}
_TRANSCRIPT_TYPES = frozenset({ResourceType.YOUTUBE, ResourceType.DRIVE})


def https_url_error(url: str, allowed_hosts: frozenset[str] | None = None) -> str | None:
    """Return an error message if `url` is not an acceptable https link, else None."""
    try:
        parts = urlsplit(url.strip())
        host = (parts.hostname or "").lower()
        has_credentials = parts.username is not None or parts.password is not None
    except ValueError:
        return "Invalid URL."
    if parts.scheme != "https" or not host:
        return "Use a full https:// URL."
    if has_credentials:
        return "URLs containing credentials are not allowed."
    if allowed_hosts is not None and host not in allowed_hosts:
        return "URL host must be one of: " + ", ".join(sorted(allowed_hosts))
    return None


def _validation_error(field_errors: dict[str, str]) -> AppError:
    return AppError(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        code=ErrorCode.VALIDATION_ERROR,
        message="Validation failed.",
        field_errors=field_errors,
    )


def _not_found(message: str) -> AppError:
    return AppError(
        status_code=status.HTTP_404_NOT_FOUND, code=ErrorCode.NOT_FOUND, message=message
    )


def _unit_dto(state: UnitState, *, owned: bool = False) -> UnitDTO:
    unit = state.unit
    return UnitDTO(
        id=unit.id,
        version_id=unit.version_id,
        title=unit.title,
        position=unit.position,
        required=unit.required,
        price_tzs=unit.price_tzs,
        owned=owned,
        locked=state.locked,
        completed=state.completed,
    )


class ContentService:
    def __init__(self, db: AsyncSession, settings: Settings, storage: ObjectStorage) -> None:
        self.db = db
        self.files = FileService(db, settings, storage)

    # ----------------------------------------------------------------- helpers

    async def _unit_and_version(self, unit_id: uuid.UUID) -> tuple[Unit, CourseVersion]:
        unit = await self.db.get(Unit, unit_id)
        if unit is None:
            raise _not_found("Unit not found.")
        return unit, await get_version_or_404(self.db, unit.version_id)

    async def _editable_unit(
        self, actor: ActorProtocol, unit_id: uuid.UUID
    ) -> tuple[Unit, CourseVersion]:
        unit, version = await self._unit_and_version(unit_id)
        await ensure_course_staff(self.db, actor, version.course_id)
        ensure_version_editable(version)
        return unit, version

    # ------------------------------------------------------------------- units

    async def list_units(self, actor: ActorProtocol, version_id: uuid.UUID) -> list[UnitDTO]:
        ensure_active_user(actor)
        version = await get_version_or_404(self.db, version_id)
        if await is_course_staff(self.db, actor, version.course_id):
            return [_unit_dto(state) for state in await unit_states(self.db, version.id, None)]
        await ensure_version_visible(self.db, actor, version)
        enrollment = await get_enrollment(self.db, version.id, actor)
        if enrollment is not None:
            return [
                _unit_dto(state, owned=True)
                for state in await unit_states(self.db, version.id, enrollment)
            ]
        owned_ids = await owned_unit_ids(self.db, actor.id, version.id)
        if not owned_ids:
            raise AppError(
                status_code=status.HTTP_403_FORBIDDEN,
                code=ErrorCode.FORBIDDEN,
                message="Enrol in this course to see its units.",
            )
        units = await load_units(self.db, version.id)
        return [
            _unit_dto(
                UnitState(unit=unit, locked=unit.id not in owned_ids, completed=False),
                owned=unit.id in owned_ids,
            )
            for unit in units
        ]

    async def create_unit(
        self, actor: ActorProtocol, version_id: uuid.UUID, data: CreateUnitRequest
    ) -> UnitDTO:
        version = await get_version_or_404(self.db, version_id)
        await ensure_course_staff(self.db, actor, version.course_id)
        ensure_version_editable(version)

        positions = set(
            (await self.db.execute(select(Unit.position).where(Unit.version_id == version.id)))
            .scalars()
            .all()
        )
        if version.structure == VersionStructure.STANDALONE and positions:
            raise AppError(
                status_code=status.HTTP_400_BAD_REQUEST,
                code=ErrorCode.INVALID_OPERATION,
                message="A standalone course has exactly one unit.",
            )
        position = data.position if data.position is not None else max(positions, default=0) + 1
        if position in positions:
            raise AppError(
                status_code=status.HTTP_409_CONFLICT,
                code=ErrorCode.CONFLICT,
                message="Another unit already uses this position.",
                field_errors={"position": "Position already used in this version."},
            )

        unit = Unit(
            version_id=version.id,
            title=data.title,
            position=position,
            required=data.required,
            price_tzs=data.price_tzs,
        )
        self.db.add(unit)
        await self.db.flush()
        return _unit_dto(UnitState(unit=unit, locked=False, completed=False))

    async def update_unit(
        self, actor: ActorProtocol, unit_id: uuid.UUID, data: UpdateUnitRequest
    ) -> UnitDTO:
        unit, _version = await self._editable_unit(actor, unit_id)
        fields = data.model_fields_set
        nulls = {name for name in ("title", "required", "position") if name in fields}
        nulls = {name for name in nulls if getattr(data, name) is None}
        if nulls:
            raise _validation_error({name: "This field cannot be null." for name in nulls})

        if data.title is not None:
            unit.title = data.title
        if data.required is not None:
            unit.required = data.required
        if "price_tzs" in fields:
            unit.price_tzs = data.price_tzs
        if data.position is not None and data.position != unit.position:
            await self._move_unit(unit, data.position)
        await self.db.flush()
        return _unit_dto(UnitState(unit=unit, locked=False, completed=False))

    async def _move_unit(self, unit: Unit, new_position: int) -> None:
        """Move a unit, shifting the units in between, without breaking unique positions.

        Rows are updated one at a time, in an order where each target position is free.
        """
        old_position = unit.position
        unit.position = 0  # temporary slot; real positions start at 1
        await self.db.flush()
        if new_position > old_position:
            stmt = (
                select(Unit)
                .where(
                    Unit.version_id == unit.version_id,
                    Unit.position > old_position,
                    Unit.position <= new_position,
                )
                .order_by(Unit.position.asc())
            )
            shift = -1
        else:
            stmt = (
                select(Unit)
                .where(
                    Unit.version_id == unit.version_id,
                    Unit.position >= new_position,
                    Unit.position < old_position,
                )
                .order_by(Unit.position.desc())
            )
            shift = 1
        for other in (await self.db.execute(stmt)).scalars().all():
            other.position += shift
            await self.db.flush()
        unit.position = new_position
        await self.db.flush()

    async def delete_unit(self, actor: ActorProtocol, unit_id: uuid.UUID) -> None:
        unit, _version = await self._editable_unit(actor, unit_id)
        progress_count = await self.db.scalar(
            select(func.count()).select_from(UnitProgress).where(UnitProgress.unit_id == unit.id)
        )
        if progress_count:
            raise AppError(
                status_code=status.HTTP_409_CONFLICT,
                code=ErrorCode.CONFLICT,
                message="This unit has learner progress and cannot be deleted.",
            )
        await delete_unit_assessments(self.db, unit.id)
        await self.db.execute(delete(UnitTool).where(UnitTool.unit_id == unit.id))
        await self.db.execute(delete(Resource).where(Resource.unit_id == unit.id))
        await self.db.delete(unit)
        await self.db.flush()

    # --------------------------------------------------------------- resources

    async def list_resources(self, actor: ActorProtocol, unit_id: uuid.UUID) -> list[ResourceDTO]:
        ensure_active_user(actor)
        unit, version = await self._unit_and_version(unit_id)
        await ensure_unit_content_access(self.db, actor, unit, version)
        rows = await self.db.execute(
            select(Resource)
            .where(Resource.unit_id == unit.id)
            .order_by(Resource.created_at, Resource.id)
        )
        return [ResourceDTO.model_validate(row) for row in rows.scalars().all()]

    async def _validated_resource_fields(
        self,
        actor: ActorProtocol,
        *,
        resource_type: ResourceType,
        file_id: uuid.UUID | None,
        url: str | None,
        text: str | None,
        transcript: str | None,
    ) -> dict[str, object]:
        """Enforce which fields each resource type uses; return normalized values."""
        errors: dict[str, str] = {}
        url = url.strip() if url is not None else None
        text = text if text is not None and text.strip() else None
        transcript = transcript if transcript is not None and transcript.strip() else None

        if resource_type == ResourceType.VIDEO_UPLOAD:
            raise _validation_error(
                {
                    "type": (
                        "Direct video file uploads are disabled; use a YouTube link "
                        "(type='youtube') instead."
                    )
                }
            )

        if resource_type in _FILE_TYPES:
            if file_id is None:
                errors["file_id"] = "An uploaded file is required for this resource type."
            else:
                file = await self.files.get_attachable(
                    actor, file_id, purpose=FilePurpose.RESOURCE, field="file_id"
                )
                if file.mime_type != "application/pdf":
                    errors["file_id"] = "pdf resources need a PDF file."
        elif file_id is not None:
            errors["file_id"] = "Not used for this resource type."

        if resource_type in _LINK_HOSTS:
            if not url:
                errors["url"] = "A link is required for this resource type."
            else:
                url_error = https_url_error(url, _LINK_HOSTS[resource_type])
                if url_error:
                    errors["url"] = url_error
        elif url:
            errors["url"] = "Not used for this resource type."

        if resource_type == ResourceType.TEXT:
            if text is None:
                errors["text"] = "Text is required for this resource type."
        elif text is not None:
            errors["text"] = "Not used for this resource type."

        if transcript is not None and resource_type not in _TRANSCRIPT_TYPES:
            errors["transcript"] = "Transcripts are only for video resources."

        if errors:
            raise _validation_error(errors)
        return {"file_id": file_id, "url": url or None, "text": text, "transcript": transcript}

    async def create_resource(
        self, actor: ActorProtocol, unit_id: uuid.UUID, data: CreateResourceRequest
    ) -> ResourceDTO:
        unit, _version = await self._editable_unit(actor, unit_id)
        fields = await self._validated_resource_fields(
            actor,
            resource_type=data.type,
            file_id=data.file_id,
            url=data.url,
            text=data.text,
            transcript=data.transcript,
        )
        resource = Resource(unit_id=unit.id, type=data.type, title=data.title, **fields)
        self.db.add(resource)
        await self.db.flush()
        return ResourceDTO.model_validate(resource)

    async def _resource_or_404(self, resource_id: uuid.UUID) -> Resource:
        resource = await self.db.get(Resource, resource_id)
        if resource is None:
            raise _not_found("Resource not found.")
        return resource

    async def update_resource(
        self, actor: ActorProtocol, resource_id: uuid.UUID, data: UpdateResourceRequest
    ) -> ResourceDTO:
        resource = await self._resource_or_404(resource_id)
        await self._editable_unit(actor, resource.unit_id)
        fields = data.model_fields_set
        if "title" in fields and data.title is None:
            raise _validation_error({"title": "This field cannot be null."})

        def merged(name: str) -> object:
            return getattr(data, name) if name in fields else getattr(resource, name)

        values = await self._validated_resource_fields(
            actor,
            resource_type=resource.type,
            file_id=merged("file_id"),  # type: ignore[arg-type]
            url=merged("url"),  # type: ignore[arg-type]
            text=merged("text"),  # type: ignore[arg-type]
            transcript=merged("transcript"),  # type: ignore[arg-type]
        )
        if data.title is not None:
            resource.title = data.title
        for name, value in values.items():
            setattr(resource, name, value)
        await self.db.flush()
        await self.db.refresh(resource)
        return ResourceDTO.model_validate(resource)

    async def delete_resource(self, actor: ActorProtocol, resource_id: uuid.UUID) -> None:
        resource = await self._resource_or_404(resource_id)
        await self._editable_unit(actor, resource.unit_id)
        await self.db.delete(resource)
        await self.db.flush()

    # ------------------------------------------------------------------- tools

    async def list_tools(self, actor: ActorProtocol) -> list[ToolDTO]:
        ensure_active_user(actor)
        rows = await self.db.execute(select(Tool).order_by(Tool.name, Tool.id))
        return [ToolDTO.model_validate(row) for row in rows.scalars().all()]

    async def create_tool(self, actor: ActorProtocol, data: CreateToolRequest) -> ToolDTO:
        ensure_roles(actor, (UserRole.SUPER_ADMIN, UserRole.TUTOR))
        url_error = https_url_error(data.url)
        if url_error:
            raise _validation_error({"url": url_error})
        tool = Tool(name=data.name, url=data.url.strip())
        self.db.add(tool)
        await self.db.flush()
        return ToolDTO.model_validate(tool)

    async def _tool_or_404(self, tool_id: uuid.UUID) -> Tool:
        tool = await self.db.get(Tool, tool_id)
        if tool is None:
            raise _not_found("Tool not found.")
        return tool

    async def update_tool(
        self, actor: ActorProtocol, tool_id: uuid.UUID, data: UpdateToolRequest
    ) -> ToolDTO:
        ensure_roles(actor, (UserRole.SUPER_ADMIN, UserRole.TUTOR))
        tool = await self._tool_or_404(tool_id)
        fields = data.model_fields_set
        nulls = {name for name in ("name", "url") if name in fields and getattr(data, name) is None}
        if nulls:
            raise _validation_error({name: "This field cannot be null." for name in nulls})
        if data.url is not None:
            url_error = https_url_error(data.url)
            if url_error:
                raise _validation_error({"url": url_error})
            tool.url = data.url.strip()
        if data.name is not None:
            tool.name = data.name
        await self.db.flush()
        return ToolDTO.model_validate(tool)

    async def delete_tool(self, actor: ActorProtocol, tool_id: uuid.UUID) -> None:
        ensure_roles(actor, (UserRole.SUPER_ADMIN, UserRole.TUTOR))
        tool = await self._tool_or_404(tool_id)
        in_use = await self.db.scalar(
            select(func.count()).select_from(UnitTool).where(UnitTool.tool_id == tool.id)
        )
        if in_use:
            raise AppError(
                status_code=status.HTTP_409_CONFLICT,
                code=ErrorCode.CONFLICT,
                message="This tool is attached to units; detach it first.",
            )
        await self.db.delete(tool)
        await self.db.flush()

    async def _unit_tool_list(self, unit_id: uuid.UUID) -> list[ToolDTO]:
        rows = await self.db.execute(
            select(Tool)
            .join(UnitTool, UnitTool.tool_id == Tool.id)
            .where(UnitTool.unit_id == unit_id)
            .order_by(Tool.name, Tool.id)
        )
        return [ToolDTO.model_validate(row) for row in rows.scalars().all()]

    async def list_unit_tools(self, actor: ActorProtocol, unit_id: uuid.UUID) -> list[ToolDTO]:
        ensure_active_user(actor)
        unit, version = await self._unit_and_version(unit_id)
        await ensure_unit_content_access(self.db, actor, unit, version)
        return await self._unit_tool_list(unit.id)

    async def set_unit_tools(
        self, actor: ActorProtocol, unit_id: uuid.UUID, data: UnitToolsRequest
    ) -> list[ToolDTO]:
        unit, _version = await self._editable_unit(actor, unit_id)
        tool_ids = list(dict.fromkeys(data.tool_ids))
        if tool_ids:
            found = set(
                (await self.db.execute(select(Tool.id).where(Tool.id.in_(tool_ids))))
                .scalars()
                .all()
            )
            missing = [str(tool_id) for tool_id in tool_ids if tool_id not in found]
            if missing:
                raise _validation_error({"tool_ids": "Unknown tools: " + ", ".join(missing)})
        await self.db.execute(delete(UnitTool).where(UnitTool.unit_id == unit.id))
        for tool_id in tool_ids:
            self.db.add(UnitTool(unit_id=unit.id, tool_id=tool_id))
        await self.db.flush()
        return await self._unit_tool_list(unit.id)
