from __future__ import annotations

import uuid
from collections.abc import Iterable
from datetime import timedelta
from pathlib import Path, PurePosixPath
from typing import Protocol

from fastapi import UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError, ErrorCode
from app.core.permissions import ActorProtocol, UserRole, ensure_active_user
from app.database.base import utc_now
from app.integrations.storage.local import ObjectStorage, ObjectTooLargeError
from app.modules.assessments.models import Assessment
from app.modules.content.models import Resource, Unit
from app.modules.courses.access import is_course_staff
from app.modules.courses.models import CourseVersion, VersionStatus
from app.modules.files.models import FilePurpose, FileStatus, StoredFile
from app.modules.files.schemas import File, FileAccess
from app.modules.progress.service import ensure_unit_content_access
from app.modules.submissions.models import Submission, SubmissionFile

# Allowed types are decided from the file's actual bytes, never from its name or the
# client-declared Content-Type (SECURITY.md §4).
ALLOWED_MIME_TYPES: dict[FilePurpose, frozenset[str]] = {
    FilePurpose.THUMBNAIL: frozenset({"image/png", "image/jpeg", "image/webp"}),
    FilePurpose.RESOURCE: frozenset({"application/pdf", "video/mp4", "video/webm"}),
    FilePurpose.SUBMISSION: frozenset({"application/pdf", "image/png", "image/jpeg", "image/webp"}),
}

UPLOAD_ROLES: dict[FilePurpose, frozenset[UserRole]] = {
    FilePurpose.THUMBNAIL: frozenset({UserRole.SUPER_ADMIN, UserRole.TUTOR}),
    FilePurpose.RESOURCE: frozenset({UserRole.SUPER_ADMIN, UserRole.TUTOR}),
    FilePurpose.SUBMISSION: frozenset({UserRole.LEARNER}),
}

_MP4_BRANDS = frozenset(
    {b"isom", b"iso2", b"iso4", b"iso5", b"iso6", b"mp41", b"mp42", b"avc1", b"M4V ", b"dash"}
)


def sniff_mime_type(head: bytes) -> str | None:
    """Identify a file type from its leading bytes (magic numbers)."""
    if head.startswith(b"%PDF-"):
        return "application/pdf"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp"
    if head[4:8] == b"ftyp" and head[8:12] in _MP4_BRANDS:
        return "video/mp4"
    if head.startswith(b"\x1a\x45\xdf\xa3"):
        return "video/webm"
    return None


def clean_filename(raw: str | None) -> str:
    name = PurePosixPath((raw or "").replace("\\", "/")).name
    name = "".join(ch for ch in name if ch.isprintable()).strip()
    return name[:255] or "upload"


class FileScanner(Protocol):
    async def is_clean(self, path: Path) -> bool: ...


class NoopScanner:
    """Accepts every file. Placeholder until malware scanning is decided (MEMORY D10)."""

    async def is_clean(self, path: Path) -> bool:
        return True


def _file_error(code: ErrorCode, message: str, *, field: str = "file") -> AppError:
    return AppError(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        code=code,
        message=message,
        field_errors={field: message},
    )


def _not_found() -> AppError:
    return AppError(
        status_code=status.HTTP_404_NOT_FOUND, code=ErrorCode.NOT_FOUND, message="File not found."
    )


class FileService:
    def __init__(
        self,
        db: AsyncSession,
        settings: Settings,
        storage: ObjectStorage,
        scanner: FileScanner | None = None,
    ) -> None:
        self.db = db
        self.settings = settings
        self.storage = storage
        self.scanner = scanner or NoopScanner()

    def _max_bytes(self, purpose: FilePurpose) -> int:
        return {
            FilePurpose.THUMBNAIL: self.settings.max_thumbnail_bytes,
            FilePurpose.RESOURCE: self.settings.max_resource_bytes,
            FilePurpose.SUBMISSION: self.settings.max_submission_bytes,
        }[purpose]

    async def upload(self, actor: ActorProtocol, upload: UploadFile, purpose: FilePurpose) -> File:
        ensure_active_user(actor)
        if actor.role not in UPLOAD_ROLES[purpose]:
            raise AppError(
                status_code=status.HTTP_403_FORBIDDEN,
                code=ErrorCode.FORBIDDEN,
                message="You cannot upload files for this purpose.",
            )

        file_id = uuid.uuid4()
        key = f"{purpose.value}/{file_id}"
        limit = self._max_bytes(purpose)
        try:
            size, head = await self.storage.save_upload(key, upload, max_bytes=limit)
        except ObjectTooLargeError as exc:
            raise _file_error(
                ErrorCode.FILE_TOO_LARGE, f"File is larger than the {limit}-byte limit."
            ) from exc

        mime_type = sniff_mime_type(head)
        if size == 0 or mime_type not in ALLOWED_MIME_TYPES[purpose]:
            await self.storage.delete(key)
            raise _file_error(
                ErrorCode.UNSUPPORTED_FILE_TYPE,
                "Unsupported or unrecognised file type for this purpose.",
            )

        clean = await self.scanner.is_clean(self.storage.local_path(key))
        if not clean:
            await self.storage.delete(key)

        row = StoredFile(
            id=file_id,
            owner_id=actor.id,
            object_key=key,
            name=clean_filename(upload.filename),
            mime_type=mime_type,
            size_bytes=size,
            purpose=purpose,
            status=FileStatus.READY if clean else FileStatus.FAILED,
        )
        self.db.add(row)
        await self.db.flush()
        return File.model_validate(row)

    async def can_view(self, actor: ActorProtocol | None, file: StoredFile) -> bool:
        """Authorize by relationship: owner, admin, or the content the file belongs to."""
        if actor is None or not actor.active:
            return False
        if actor.role == UserRole.SUPER_ADMIN or file.owner_id == actor.id:
            return True

        if file.purpose == FilePurpose.THUMBNAIL:
            versions = await self.db.execute(
                select(CourseVersion).where(CourseVersion.thumbnail_file_id == file.id)
            )
            for version in versions.scalars().all():
                if version.status != VersionStatus.DRAFT or await is_course_staff(
                    self.db, actor, version.course_id
                ):
                    return True
            return False

        if file.purpose == FilePurpose.RESOURCE:
            rows = await self.db.execute(
                select(Unit, CourseVersion)
                .join(Resource, Resource.unit_id == Unit.id)
                .join(CourseVersion, CourseVersion.id == Unit.version_id)
                .where(Resource.file_id == file.id)
            )
            for unit, version in rows.all():
                try:
                    await ensure_unit_content_access(self.db, actor, unit, version)
                except AppError:
                    continue
                return True
            return False

        # Submission files: the learner (owner), an admin, or staff of the course whose
        # assessment received the submission. Never other learners.
        rows = await self.db.execute(
            select(CourseVersion.course_id)
            .join(Unit, Unit.version_id == CourseVersion.id)
            .join(Assessment, Assessment.unit_id == Unit.id)
            .join(Submission, Submission.assessment_id == Assessment.id)
            .join(SubmissionFile, SubmissionFile.submission_id == Submission.id)
            .where(SubmissionFile.file_id == file.id)
            .distinct()
        )
        for course_id in rows.scalars().all():
            if await is_course_staff(self.db, actor, course_id):
                return True
        return False

    async def _visible_file(self, actor: ActorProtocol, file_id: uuid.UUID) -> StoredFile:
        ensure_active_user(actor)
        file = await self.db.get(StoredFile, file_id)
        # Unknown and unauthorized files look the same, so file IDs cannot be probed.
        if file is None or not await self.can_view(actor, file):
            raise _not_found()
        return file

    async def get(self, actor: ActorProtocol, file_id: uuid.UUID) -> File:
        return File.model_validate(await self._visible_file(actor, file_id))

    async def issue_access_url(self, actor: ActorProtocol, file_id: uuid.UUID) -> FileAccess:
        file = await self._visible_file(actor, file_id)
        if file.status != FileStatus.READY:
            raise AppError(
                status_code=status.HTTP_409_CONFLICT,
                code=ErrorCode.CONFLICT,
                message="File is not ready.",
            )
        expires_at = utc_now() + timedelta(seconds=self.settings.file_url_expire_seconds)
        return FileAccess(
            url=self.storage.signed_url(file_id=file.id, expires_at=expires_at),
            expires_at=expires_at,
        )

    async def thumbnail_urls(self, file_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, str]:
        """Signed URLs for ready thumbnails (public catalogue metadata)."""
        ids = set(file_ids)
        if not ids:
            return {}
        result = await self.db.execute(
            select(StoredFile.id).where(
                StoredFile.id.in_(ids),
                StoredFile.purpose == FilePurpose.THUMBNAIL,
                StoredFile.status == FileStatus.READY,
            )
        )
        expires_at = utc_now() + timedelta(seconds=self.settings.file_url_expire_seconds)
        return {
            file_id: self.storage.signed_url(file_id=file_id, expires_at=expires_at)
            for file_id in result.scalars().all()
        }

    async def get_attachable(
        self,
        actor: ActorProtocol,
        file_id: uuid.UUID,
        *,
        purpose: FilePurpose,
        field: str,
    ) -> StoredFile:
        """A ready file of the right purpose that the actor uploaded (admins: any)."""
        file = await self.db.get(StoredFile, file_id)
        if (
            file is None
            or file.purpose != purpose
            or file.status != FileStatus.READY
            or (actor.role != UserRole.SUPER_ADMIN and file.owner_id != actor.id)
        ):
            message = f"Unknown or unusable {purpose.value} file."
            raise AppError(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                code=ErrorCode.VALIDATION_ERROR,
                message=message,
                field_errors={field: message},
            )
        return file

    async def open_signed_content(
        self, file_id: uuid.UUID, *, expires: int, signature: str
    ) -> tuple[StoredFile, Path]:
        if not self.storage.verify_signature(file_id=file_id, expires=expires, signature=signature):
            raise AppError(
                status_code=status.HTTP_403_FORBIDDEN,
                code=ErrorCode.FORBIDDEN,
                message="Invalid or expired file link.",
            )
        file = await self.db.get(StoredFile, file_id)
        if file is None or file.status != FileStatus.READY:
            raise _not_found()
        path = self.storage.local_path(file.object_key)
        if not path.is_file():
            raise _not_found()
        return file, path
