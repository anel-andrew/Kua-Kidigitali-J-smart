from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Sequence

from fastapi import status
from sqlalchemy import ColumnElement, Select, String, cast, delete, func, literal, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError, ErrorCode
from app.core.pagination import PageParams, PaginatedResponse, paginate
from app.core.permissions import ActorProtocol, UserRole, ensure_active_user, ensure_roles
from app.database.base import utc_now
from app.integrations.storage.local import ObjectStorage
from app.modules.assessments.models import Assessment
from app.modules.auth.models import User as UserModel
from app.modules.auth.schemas import User as UserDTO
from app.modules.content.models import Resource, Unit
from app.modules.courses.access import (
    assigned_tutor_ids,
    ensure_course_staff,
    ensure_version_editable,
    ensure_version_visible,
    get_course_or_404,
    get_version_or_404,
    is_course_staff,
)
from app.modules.courses.models import (
    AccessType,
    Course,
    CourseTutor,
    CourseVersion,
    VersionStatus,
    VersionStructure,
)
from app.modules.courses.schemas import (
    AssignTutorsRequest,
    CreateCourseRequest,
    OutlineItem,
    UpdateVersionRequest,
    Version,
    VersionSummary,
    clean_tags,
    price_field_errors,
)
from app.modules.files.models import FilePurpose
from app.modules.files.service import FileService
from app.modules.notifications.service import notify_new_version
from app.modules.progress.models import Enrollment

_NON_NULLABLE_FIELDS = frozenset({"title", "tags", "structure", "access_type", "price_tzs"})


def _validation_error(
    field_errors: dict[str, str], message: str = "Validation failed."
) -> AppError:
    return AppError(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        code=ErrorCode.VALIDATION_ERROR,
        message=message,
        field_errors=field_errors,
    )


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class CourseService:
    def __init__(self, db: AsyncSession, settings: Settings, storage: ObjectStorage) -> None:
        self.db = db
        self.settings = settings
        self.files = FileService(db, settings, storage)

    # ----------------------------------------------------------------- helpers

    def _search_predicate(self, search: str) -> ColumnElement[bool]:
        pattern = f"%{_escape_like(search.strip())}%"
        return or_(
            CourseVersion.title.ilike(pattern, escape="\\"),
            CourseVersion.description.ilike(pattern, escape="\\"),
        )

    def _tag_predicate(self, tag: str) -> ColumnElement[bool]:
        if self.db.get_bind().dialect.name == "postgresql":
            return literal(tag) == func.any(CourseVersion.tags)
        # Non-PostgreSQL test dialects store tags as JSON text.
        return cast(CourseVersion.tags, String).like(f'%"{_escape_like(tag)}"%', escape="\\")

    @staticmethod
    def _check_price(access_type: AccessType, price_tzs: int) -> None:
        errors = price_field_errors(access_type, price_tzs)
        if errors:
            raise _validation_error(errors, "Invalid price for this access type.")

    async def summaries(
        self, versions: Sequence[CourseVersion], actor: ActorProtocol | None
    ) -> list[VersionSummary]:
        """Catalogue views (public metadata plus `owned`) for the given versions."""
        return await self._summaries(versions, actor)

    async def _summaries(
        self, versions: Sequence[CourseVersion], actor: ActorProtocol | None
    ) -> list[VersionSummary]:
        ids = [version.id for version in versions]
        if not ids:
            return []

        outline: dict[uuid.UUID, list[OutlineItem]] = defaultdict(list)
        unit_rows = await self.db.execute(
            select(Unit.version_id, Unit.id, Unit.position, Unit.title, Unit.price_tzs)
            .where(Unit.version_id.in_(ids))
            .order_by(Unit.version_id, Unit.position)
        )
        for version_id, unit_id, position, title, unit_price in unit_rows.all():
            outline[version_id].append(
                OutlineItem(
                    unit_id=unit_id,
                    position=position,
                    title=title,
                    price_tzs=unit_price,
                )
            )

        owned: set[uuid.UUID] = set()
        if actor is not None and actor.role == UserRole.LEARNER:
            owned_rows = await self.db.execute(
                select(Enrollment.version_id).where(
                    Enrollment.learner_id == actor.id, Enrollment.version_id.in_(ids)
                )
            )
            owned = set(owned_rows.scalars().all())

        thumbnails = await self.files.thumbnail_urls(
            version.thumbnail_file_id
            for version in versions
            if version.thumbnail_file_id is not None
        )

        return [
            VersionSummary(
                **Version.model_validate(version).model_dump(),
                owned=version.id in owned,
                public_outline=outline[version.id],
                thumbnail_url=thumbnails.get(version.thumbnail_file_id)
                if version.thumbnail_file_id
                else None,
            )
            for version in versions
        ]

    async def _paginate(
        self,
        stmt: Select[tuple[CourseVersion]],
        *,
        params: PageParams,
        actor: ActorProtocol | None,
    ) -> PaginatedResponse[VersionSummary]:
        total = int(
            await self.db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
            or 0
        )
        rows = await self.db.execute(stmt.offset(params.offset).limit(params.page_size))
        items = await self._summaries(list(rows.scalars().all()), actor)
        return paginate(items, total=total, params=params)

    # --------------------------------------------------------------- catalogue

    async def list_catalogue(
        self,
        actor: ActorProtocol | None,
        *,
        params: PageParams,
        search: str | None,
        tag: str | None,
        access_type: AccessType | None,
    ) -> PaginatedResponse[VersionSummary]:
        """Latest published edition of each course (older editions stay in My Courses)."""
        if actor is not None:
            ensure_active_user(actor)
        latest = (
            select(
                CourseVersion.course_id,
                func.max(CourseVersion.version_number).label("latest_number"),
            )
            .where(CourseVersion.status == VersionStatus.PUBLISHED)
            .group_by(CourseVersion.course_id)
            .subquery()
        )
        stmt = select(CourseVersion).join(
            latest,
            (CourseVersion.course_id == latest.c.course_id)
            & (CourseVersion.version_number == latest.c.latest_number),
        )
        if search and search.strip():
            stmt = stmt.where(self._search_predicate(search))
        if tag:
            try:
                cleaned = clean_tags([tag])
            except ValueError as exc:
                raise _validation_error({"tag": str(exc)}) from exc
            if cleaned:
                stmt = stmt.where(self._tag_predicate(cleaned[0]))
        if access_type is not None:
            stmt = stmt.where(CourseVersion.access_type == access_type)
        stmt = stmt.order_by(CourseVersion.published_at.desc(), CourseVersion.id)
        return await self._paginate(stmt, params=params, actor=actor)

    async def list_staff_courses(
        self,
        actor: ActorProtocol,
        *,
        params: PageParams,
        search: str | None,
        status_filter: VersionStatus | None,
    ) -> PaginatedResponse[VersionSummary]:
        """All versions (drafts included) the actor manages: admin sees all, tutors assigned."""
        ensure_roles(actor, (UserRole.SUPER_ADMIN, UserRole.TUTOR))
        stmt = select(CourseVersion)
        if actor.role == UserRole.TUTOR:
            stmt = stmt.join(CourseTutor, CourseTutor.course_id == CourseVersion.course_id).where(
                CourseTutor.tutor_id == actor.id
            )
        if search and search.strip():
            stmt = stmt.where(self._search_predicate(search))
        if status_filter is not None:
            stmt = stmt.where(CourseVersion.status == status_filter)
        stmt = stmt.order_by(CourseVersion.updated_at.desc(), CourseVersion.id)
        return await self._paginate(stmt, params=params, actor=actor)

    # ----------------------------------------------------------------- courses

    async def create_course(self, actor: ActorProtocol, data: CreateCourseRequest) -> Version:
        """Create a course and its first draft. A tutor creator is assigned automatically."""
        ensure_roles(actor, (UserRole.SUPER_ADMIN, UserRole.TUTOR))
        self._check_price(data.access_type, data.price_tzs)
        if data.thumbnail_file_id is not None:
            await self.files.get_attachable(
                actor,
                data.thumbnail_file_id,
                purpose=FilePurpose.THUMBNAIL,
                field="thumbnail_file_id",
            )

        course = Course(created_by=actor.id)
        self.db.add(course)
        await self.db.flush()
        if actor.role == UserRole.TUTOR:
            self.db.add(CourseTutor(course_id=course.id, tutor_id=actor.id))

        version = CourseVersion(
            course_id=course.id,
            version_number=1,
            title=data.title,
            description=data.description,
            thumbnail_file_id=data.thumbnail_file_id,
            tags=data.tags,
            structure=data.structure,
            access_type=data.access_type,
            price_tzs=data.price_tzs,
            release_notes=data.release_notes,
        )
        self.db.add(version)
        await self.db.flush()
        return Version.model_validate(version)

    async def assign_tutors(
        self, actor: ActorProtocol, course_id: uuid.UUID, data: AssignTutorsRequest
    ) -> list[UserDTO]:
        """Replace the course's tutor assignments (super_admin only)."""
        ensure_roles(actor, (UserRole.SUPER_ADMIN,))
        await get_course_or_404(self.db, course_id)

        tutor_ids = list(dict.fromkeys(data.tutor_ids))
        found: dict[uuid.UUID, UserModel] = {}
        if tutor_ids:
            rows = await self.db.execute(select(UserModel).where(UserModel.id.in_(tutor_ids)))
            found = {user.id: user for user in rows.scalars().all()}
        invalid = [
            str(tutor_id)
            for tutor_id in tutor_ids
            if tutor_id not in found
            or found[tutor_id].role != UserRole.TUTOR
            or not found[tutor_id].active
        ]
        if invalid:
            raise _validation_error(
                {"tutor_ids": "Not active tutors: " + ", ".join(invalid)},
                "Only active tutors can be assigned to a course.",
            )

        await self.db.execute(
            delete(CourseTutor).where(
                CourseTutor.course_id == course_id, CourseTutor.tutor_id.not_in(tutor_ids)
            )
        )
        current = await assigned_tutor_ids(self.db, course_id)
        for tutor_id in tutor_ids:
            if tutor_id not in current:
                self.db.add(CourseTutor(course_id=course_id, tutor_id=tutor_id))
        await self.db.flush()
        return [UserDTO.model_validate(found[tutor_id]) for tutor_id in tutor_ids]

    async def list_tutors(self, actor: ActorProtocol, course_id: uuid.UUID) -> list[UserDTO]:
        """The tutors assigned to a course (super_admin, or a tutor assigned to it)."""
        await get_course_or_404(self.db, course_id)
        await ensure_course_staff(self.db, actor, course_id)
        rows = await self.db.execute(
            select(UserModel)
            .join(CourseTutor, CourseTutor.tutor_id == UserModel.id)
            .where(CourseTutor.course_id == course_id)
            .order_by(UserModel.name, UserModel.id)
        )
        return [UserDTO.model_validate(user) for user in rows.scalars().all()]

    # ---------------------------------------------------------------- versions

    async def list_versions(
        self, actor: ActorProtocol, course_id: uuid.UUID, *, params: PageParams
    ) -> PaginatedResponse[VersionSummary]:
        ensure_active_user(actor)
        await get_course_or_404(self.db, course_id)
        stmt = select(CourseVersion).where(CourseVersion.course_id == course_id)
        if not await is_course_staff(self.db, actor, course_id):
            owned = select(Enrollment.version_id).where(Enrollment.learner_id == actor.id)
            stmt = stmt.where(
                or_(
                    CourseVersion.status == VersionStatus.PUBLISHED,
                    CourseVersion.id.in_(owned),
                )
            )
        stmt = stmt.order_by(CourseVersion.version_number.desc())
        return await self._paginate(stmt, params=params, actor=actor)

    async def create_version(self, actor: ActorProtocol, course_id: uuid.UUID) -> Version:
        """Create a blank draft edition: only the parent ID and the next version number."""
        await get_course_or_404(self.db, course_id)
        await ensure_course_staff(self.db, actor, course_id)

        # Lock the parent so concurrent requests allocate distinct numbers; the unique
        # constraint on (course_id, version_number) is the backstop.
        await self.db.execute(select(Course.id).where(Course.id == course_id).with_for_update())
        latest = await self.db.scalar(
            select(func.max(CourseVersion.version_number)).where(
                CourseVersion.course_id == course_id
            )
        )
        version = CourseVersion(course_id=course_id, version_number=(latest or 0) + 1)
        self.db.add(version)
        try:
            await self.db.flush()
        except IntegrityError as exc:
            await self.db.rollback()
            raise AppError(
                status_code=status.HTTP_409_CONFLICT,
                code=ErrorCode.CONFLICT,
                message="Another version was created at the same time. Please retry.",
            ) from exc
        return Version.model_validate(version)

    async def get_version(
        self, actor: ActorProtocol | None, version_id: uuid.UUID
    ) -> VersionSummary:
        version = await get_version_or_404(self.db, version_id)
        await ensure_version_visible(self.db, actor, version)
        return (await self._summaries([version], actor))[0]

    async def update_version(
        self, actor: ActorProtocol, version_id: uuid.UUID, data: UpdateVersionRequest
    ) -> Version:
        version = await get_version_or_404(self.db, version_id)
        await ensure_course_staff(self.db, actor, version.course_id)
        ensure_version_editable(version)

        fields = data.model_fields_set
        null_fields = {
            name for name in fields & _NON_NULLABLE_FIELDS if getattr(data, name) is None
        }
        if null_fields:
            raise _validation_error({name: "This field cannot be null." for name in null_fields})

        if data.structure is not None and data.structure != version.structure:
            if version.status != VersionStatus.DRAFT:
                raise AppError(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    code=ErrorCode.INVALID_OPERATION,
                    message="Structure can only change while the version is a draft.",
                )
            if data.structure == VersionStructure.STANDALONE:
                unit_count = await self.db.scalar(
                    select(func.count()).select_from(Unit).where(Unit.version_id == version.id)
                )
                if (unit_count or 0) > 1:
                    raise AppError(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        code=ErrorCode.INVALID_OPERATION,
                        message="A standalone course can have only one unit.",
                    )

        self._check_price(
            data.access_type if data.access_type is not None else version.access_type,
            data.price_tzs if data.price_tzs is not None else version.price_tzs,
        )
        if "thumbnail_file_id" in fields and data.thumbnail_file_id is not None:
            await self.files.get_attachable(
                actor,
                data.thumbnail_file_id,
                purpose=FilePurpose.THUMBNAIL,
                field="thumbnail_file_id",
            )

        for name in fields:
            setattr(version, name, getattr(data, name))
        await self.db.flush()
        await self.db.refresh(version)
        return Version.model_validate(version)

    async def publish_version(self, actor: ActorProtocol, version_id: uuid.UUID) -> Version:
        version = await get_version_or_404(self.db, version_id)
        await ensure_course_staff(self.db, actor, version.course_id)
        if version.status != VersionStatus.DRAFT:
            raise AppError(
                status_code=status.HTTP_409_CONFLICT,
                code=ErrorCode.CONFLICT,
                message="Only draft versions can be published.",
            )

        errors: dict[str, str] = {}
        if not version.title:
            errors["title"] = "A title is required before publishing."
        errors.update(price_field_errors(version.access_type, version.price_tzs))

        unit_rows = (
            await self.db.execute(
                select(
                    Unit.title,
                    func.count(func.distinct(Resource.id)),
                    func.count(func.distinct(Assessment.id)),
                )
                .outerjoin(Resource, Resource.unit_id == Unit.id)
                .outerjoin(Assessment, Assessment.unit_id == Unit.id)
                .where(Unit.version_id == version.id)
                .group_by(Unit.id, Unit.title, Unit.position)
                .order_by(Unit.position)
            )
        ).all()
        if not unit_rows:
            errors["units"] = "Add at least one unit before publishing."
        elif version.structure == VersionStructure.STANDALONE and len(unit_rows) != 1:
            errors["units"] = "A standalone course must have exactly one unit."
        empty_units = [
            title
            for title, resource_count, assessment_count in unit_rows
            if resource_count == 0 and assessment_count == 0
        ]
        if empty_units:
            errors["resources"] = (
                "Every unit needs at least one resource or assessment. Empty: "
                + ", ".join(empty_units[:10])
            )
        if errors:
            raise AppError(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                code=ErrorCode.PUBLISH_VALIDATION_FAILED,
                message="This version is not ready to publish.",
                field_errors=errors,
            )

        version.status = VersionStatus.PUBLISHED
        version.published_at = utc_now()
        await self.db.flush()
        # Same transaction: the version is published only if its notices are recorded too.
        await notify_new_version(self.db, version)
        await self.db.refresh(version)
        return Version.model_validate(version)

    async def archive_version(self, actor: ActorProtocol, version_id: uuid.UUID) -> Version:
        """Remove a version from the catalogue. Existing learners keep their access."""
        version = await get_version_or_404(self.db, version_id)
        await ensure_course_staff(self.db, actor, version.course_id)
        if version.status != VersionStatus.PUBLISHED:
            raise AppError(
                status_code=status.HTTP_409_CONFLICT,
                code=ErrorCode.CONFLICT,
                message="Only published versions can be archived.",
            )
        version.status = VersionStatus.ARCHIVED
        await self.db.flush()
        await self.db.refresh(version)
        return Version.model_validate(version)
