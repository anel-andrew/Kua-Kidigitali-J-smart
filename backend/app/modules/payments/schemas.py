from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict

from app.core.types import UTCDateTime
from app.modules.payments.models import PaymentStatus


class CreatePaymentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version_id: uuid.UUID
    # Optional: omit to buy the Full Bundle, or pass a unit_id to buy one Individual Module.
    unit_id: uuid.UUID | None = None


class Payment(BaseModel):
    """Shared API `Payment` DTO. Open `checkout_url` (Snippe hosted checkout) to pay; access is
    granted only after Snippe confirms the payment to the server."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    version_id: uuid.UUID
    unit_id: uuid.UUID | None = None
    learner_id: uuid.UUID
    amount_tzs: int
    currency: str
    status: PaymentStatus
    provider_reference: str | None
    checkout_url: str | None
    created_at: UTCDateTime
    confirmed_at: UTCDateTime | None


class WebhookAck(BaseModel):
    status: str
