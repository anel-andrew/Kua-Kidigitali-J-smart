from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utc_now
from app.database.types import enum_type


class PaymentStatus(StrEnum):
    PENDING = "pending"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


class Payment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A learner's purchase of one paid course version. The amount is copied from the database
    price when the payment is created; success is recorded only from a verified Snippe event
    or a server-side status check (reconciliation), never from the checkout redirect."""

    __tablename__ = "payments"
    __table_args__ = (
        UniqueConstraint("learner_id", "idempotency_key", name="uq_payments_learner_key"),
        CheckConstraint("amount_tzs >= 500", name="amount_tzs_minimum"),
    )

    learner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("course_versions.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    # Null = Full Bundle purchase of `version_id`; set = Individual Module purchase of `unit_id`.
    unit_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("units.id", ondelete="RESTRICT"), index=True, nullable=True
    )
    amount_tzs: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="TZS")
    status: Mapped[PaymentStatus] = mapped_column(
        enum_type(PaymentStatus, "payment_status"),
        index=True,
        nullable=False,
        default=PaymentStatus.PENDING,
    )
    # The client's Idempotency-Key (per learner). Never forwarded to Snippe.
    idempotency_key: Mapped[str] = mapped_column(String(100), nullable=False)
    # Server-derived key sent to Snippe (at most 30 characters).
    provider_idempotency_key: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    provider_reference: Mapped[str | None] = mapped_column(String(100), unique=True, nullable=True)
    provider_payment_reference: Mapped[str | None] = mapped_column(String(100), nullable=True)
    checkout_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    failure_reason: Mapped[str | None] = mapped_column(String(100), nullable=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PaymentEvent(UUIDPrimaryKeyMixin, Base):
    """Every verified Snippe webhook, keyed by its event `id` so a redelivery is ignored.
    Stores no customer data."""

    __tablename__ = "payment_events"

    provider_event_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)
    payment_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("payments.id", ondelete="RESTRICT"), index=True, nullable=True
    )
    outcome: Mapped[str] = mapped_column(String(50), nullable=False)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now(), nullable=False
    )
