from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Response

from app.core.pagination import PageParams, PaginatedResponse, get_page_params
from app.core.permissions import get_current_user
from app.database.session import DbSession
from app.modules.auth.models import User as UserModel
from app.modules.certificates.schemas import Certificate, CertificateVerification
from app.modules.certificates.service import CertificateService

router = APIRouter(tags=["certificates"])


def get_certificate_service(db: DbSession) -> CertificateService:
    return CertificateService(db)


ServiceDep = Annotated[CertificateService, Depends(get_certificate_service)]
CurrentUserDep = Annotated[UserModel, Depends(get_current_user)]
PageParamsDep = Annotated[PageParams, Depends(get_page_params)]


@router.get(
    "/me/certificates",
    response_model=PaginatedResponse[Certificate],
    summary="List graduation certificates earned by the authenticated learner",
)
async def list_my_certificates(
    params: PageParamsDep,
    actor: CurrentUserDep,
    service: ServiceDep,
) -> PaginatedResponse[Certificate]:
    return await service.list_mine(actor, params=params)


@router.get(
    "/certificates/{id}/download",
    responses={200: {"content": {"application/pdf": {}}, "description": "PDF Certificate"}},
    summary="Download earned PDF certificate (owner or course staff)",
)
async def download_certificate(
    id: uuid.UUID,
    actor: CurrentUserDep,
    service: ServiceDep,
) -> Response:
    cert, pdf_bytes = await service.download_pdf(actor, id)
    filename = f"KuaKidijitali-Certificate-{cert.certificate_code}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get(
    "/certificates/verify/{certificate_code}",
    response_model=CertificateVerification,
    summary="Verify a Kua Kidijitali certificate code (public)",
)
async def verify_certificate(
    certificate_code: str,
    service: ServiceDep,
) -> CertificateVerification:
    return await service.verify(certificate_code)
