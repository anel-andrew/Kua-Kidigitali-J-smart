from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Query, UploadFile, status
from fastapi import File as FormFile
from fastapi.responses import FileResponse

from app.core.config import Settings, get_settings
from app.core.permissions import get_current_user
from app.database.session import DbSession
from app.integrations.storage.local import StorageDep
from app.modules.auth.models import User as UserModel
from app.modules.files.models import FilePurpose
from app.modules.files.schemas import File, FileAccess
from app.modules.files.service import FileService

router = APIRouter(prefix="/files", tags=["files"])


def get_file_service(
    db: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
    storage: StorageDep,
) -> FileService:
    return FileService(db, settings, storage)


FileServiceDep = Annotated[FileService, Depends(get_file_service)]
CurrentUserDep = Annotated[UserModel, Depends(get_current_user)]


@router.post(
    "",
    response_model=File,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a file (validated by content type and size, stored privately)",
)
async def upload_file(
    file: Annotated[UploadFile, FormFile()],
    purpose: Annotated[FilePurpose, Form()],
    actor: CurrentUserDep,
    service: FileServiceDep,
) -> File:
    return await service.upload(actor, file, purpose)


@router.get("/{id}", response_model=File, summary="Get file metadata and status")
async def get_file(id: uuid.UUID, actor: CurrentUserDep, service: FileServiceDep) -> File:
    return await service.get(actor, id)


@router.get(
    "/{id}/access",
    response_model=FileAccess,
    summary="Issue a short-lived signed URL for an authorized file",
)
async def get_file_access(
    id: uuid.UUID, actor: CurrentUserDep, service: FileServiceDep
) -> FileAccess:
    return await service.issue_access_url(actor, id)


@router.get("/{id}/content", include_in_schema=False)
async def download_file_content(
    id: uuid.UUID,
    service: FileServiceDep,
    expires: Annotated[int, Query()],
    signature: Annotated[str, Query(max_length=128)],
) -> FileResponse:
    """Serve file bytes for a valid signed link (local storage backend only).

    The signature is the authorization, as with an object store's presigned URL.
    """
    file, path = await service.open_signed_content(id, expires=expires, signature=signature)
    return FileResponse(
        path,
        media_type=file.mime_type,
        filename=file.name,
        content_disposition_type="inline",
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=60"},
    )
