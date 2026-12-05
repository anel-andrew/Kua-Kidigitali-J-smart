from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Request, Response, status

from app.core.config import Settings, get_settings
from app.core.pagination import PageParams, PaginatedResponse, get_page_params
from app.core.permissions import get_current_user
from app.database.session import DbSession
from app.integrations.snippe.client import PaymentProvider, get_payment_provider
from app.modules.auth.models import User as UserModel
from app.modules.payments.models import PaymentStatus
from app.modules.payments.schemas import CreatePaymentRequest, Payment, WebhookAck
from app.modules.payments.service import PaymentService

router = APIRouter(tags=["payments"])


def get_payment_service(
    db: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
    provider: Annotated[PaymentProvider, Depends(get_payment_provider)],
) -> PaymentService:
    return PaymentService(db, settings, provider)


ServiceDep = Annotated[PaymentService, Depends(get_payment_service)]
CurrentUserDep = Annotated[UserModel, Depends(get_current_user)]
PageParamsDep = Annotated[PageParams, Depends(get_page_params)]


@router.post(
    "/payments",
    response_model=Payment,
    status_code=status.HTTP_201_CREATED,
    responses={200: {"model": Payment, "description": "Same Idempotency-Key: original payment"}},
    summary="Start buying a paid version; open checkout_url to pay (learner)",
)
async def create_payment(
    payload: CreatePaymentRequest,
    response: Response,
    actor: CurrentUserDep,
    service: ServiceDep,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=100)],
) -> Payment:
    payment, created = await service.create(
        actor, payload.version_id, idempotency_key, unit_id=payload.unit_id
    )
    if not created:
        response.status_code = status.HTTP_200_OK
    return payment


@router.get("/payments/{id}", response_model=Payment, summary="One payment (owner or super admin)")
async def get_payment(id: uuid.UUID, actor: CurrentUserDep, service: ServiceDep) -> Payment:
    return await service.get(actor, id)


@router.get(
    "/payments", response_model=PaginatedResponse[Payment], summary="All payments (super admin)"
)
async def list_payments(
    params: PageParamsDep,
    actor: CurrentUserDep,
    service: ServiceDep,
    status_filter: Annotated[PaymentStatus | None, Query(alias="status")] = None,
    version_id: Annotated[uuid.UUID | None, Query()] = None,
) -> PaginatedResponse[Payment]:
    return await service.list_all(
        actor, params=params, status_filter=status_filter, version_id=version_id
    )


@router.post(
    "/payments/snippe/webhook",
    response_model=WebhookAck,
    summary="Snippe event receiver (HMAC-SHA256 verified; provider-facing only)",
)
async def snippe_webhook(
    request: Request,
    service: ServiceDep,
    x_webhook_timestamp: Annotated[str | None, Header()] = None,
    x_webhook_signature: Annotated[str | None, Header()] = None,
) -> WebhookAck:
    raw_body = await request.body()  # verify the bytes as received, never re-serialized JSON
    outcome = await service.handle_webhook(raw_body, x_webhook_timestamp, x_webhook_signature)
    return WebhookAck(status=outcome)
