"""BE-09 payments: Snippe hosted checkout, verified webhooks and reconciliation.

Invariants (SECURITY.md, CLAUDE.md rule 2):
- the amount always comes from the database price, never from the client;
- the pending payment is committed before Snippe is called, so an outage is recoverable;
- access is granted only from a signature-verified event (or a server-side status check) whose
  payment, amount and currency match; the checkout redirect never unlocks anything;
- every event `id` is processed once; success writes payment, enrollment and notification in
  one transaction.
"""

from __future__ import annotations

import base64
import json
import logging
import uuid
from collections.abc import Mapping
from datetime import timedelta
from typing import Any

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError, ErrorCode
from app.core.pagination import PageParams, PaginatedResponse, paginate
from app.core.permissions import ActorProtocol, UserRole, ensure_active_user, ensure_roles
from app.database.base import utc_now
from app.integrations.snippe.client import (
    PaymentProvider,
    ProviderRejectedError,
    ProviderUnavailableError,
    WebhookVerificationError,
    verify_webhook,
)
from app.modules.content.models import Unit
from app.modules.courses.access import ensure_version_visible, get_enrollment, get_version_or_404
from app.modules.courses.models import AccessType, CourseVersion, VersionStatus
from app.modules.grading.policy import as_utc
from app.modules.notifications.models import NotificationType
from app.modules.notifications.service import enqueue_notice
from app.modules.payments.models import Payment, PaymentEvent, PaymentStatus
from app.modules.payments.schemas import Payment as PaymentDTO
from app.modules.progress.models import Enrollment, UnitEntitlement

logger = logging.getLogger(__name__)

WEBHOOK_PATH = "/api/v1/payments/snippe/webhook"
_CLOSED_EVENTS = {
    "payment.failed": PaymentStatus.FAILED,
    "payment.expired": PaymentStatus.CANCELLED,
    "payment.voided": PaymentStatus.CANCELLED,
}
_CLOSED_SESSIONS = {"expired": PaymentStatus.CANCELLED, "cancelled": PaymentStatus.CANCELLED}


def provider_idempotency_key(payment_id: uuid.UUID) -> str:
    """22-character base64url of the payment UUID: unique and within Snippe's 30-char limit."""
    return base64.urlsafe_b64encode(payment_id.bytes).rstrip(b"=").decode()


def _https_or_none(url: str | None) -> str | None:
    if url and url.startswith("https://") and len(url) <= 500:
        return url
    return None


class PaymentService:
    def __init__(self, db: AsyncSession, settings: Settings, provider: PaymentProvider) -> None:
        self.db = db
        self.settings = settings
        self.provider = provider

    # ----------------------------------------------------------------- helpers

    async def _by_key(self, learner_id: uuid.UUID, key: str) -> Payment | None:
        result = await self.db.execute(
            select(Payment).where(Payment.learner_id == learner_id, Payment.idempotency_key == key)
        )
        return result.scalar_one_or_none()

    def _webhook_url(self) -> str | None:
        # Snippe only accepts https URLs; local development relies on reconciliation instead.
        return _https_or_none(self.settings.public_api_base_url.rstrip("/") + WEBHOOK_PATH)

    async def _open_checkout(self, payment: Payment, actor: ActorProtocol) -> None:
        version = await get_version_or_404(self.db, payment.version_id)
        try:
            session = await self.provider.create_session(
                amount=payment.amount_tzs,
                description=f"Kua Kidijitali: {version.title or 'Kozi'}",
                customer={
                    "name": str(getattr(actor, "name", "") or ""),
                    "email": str(getattr(actor, "email", "") or ""),
                },
                metadata={"payment_id": str(payment.id)},
                idempotency_key=payment.provider_idempotency_key,
                webhook_url=self._webhook_url(),
                redirect_url=_https_or_none(self.settings.payment_redirect_url),
                expires_in=self.settings.payment_session_expires_seconds,
            )
        except ProviderUnavailableError as exc:
            # The pending payment is already committed; the same Idempotency-Key retries safely.
            logger.warning("Snippe unavailable while opening checkout for payment %s", payment.id)
            raise AppError(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                code=ErrorCode.PROVIDER_UNAVAILABLE,
                message="The payment provider is unavailable. Retry with the same key.",
            ) from exc
        except ProviderRejectedError as exc:
            payment.status = PaymentStatus.FAILED
            payment.failure_reason = "provider_rejected"
            await self.db.commit()
            raise AppError(
                status_code=status.HTTP_502_BAD_GATEWAY,
                code=ErrorCode.PROVIDER_UNAVAILABLE,
                message="The payment provider refused this payment.",
            ) from exc
        payment.provider_reference = session.reference
        payment.checkout_url = session.checkout_url
        await self.db.flush()

    async def _grant(self, payment: Payment, provider_payment_reference: str | None) -> None:
        """Mark success and grant permanent access to the full version or individual module."""
        payment.status = PaymentStatus.SUCCEEDED
        payment.failure_reason = None
        payment.confirmed_at = utc_now()
        if provider_payment_reference:
            payment.provider_payment_reference = provider_payment_reference
        version = await self.db.get(CourseVersion, payment.version_id)
        if payment.unit_id is None:
            existing = (
                await self.db.execute(
                    select(Enrollment).where(
                        Enrollment.version_id == payment.version_id,
                        Enrollment.learner_id == payment.learner_id,
                    )
                )
            ).scalar_one_or_none()
            if existing is None:
                self.db.add(
                    Enrollment(version_id=payment.version_id, learner_id=payment.learner_id)
                )
            item_label = version.title if version else "kozi"
        else:
            existing_unit = (
                await self.db.execute(
                    select(UnitEntitlement).where(
                        UnitEntitlement.learner_id == payment.learner_id,
                        UnitEntitlement.unit_id == payment.unit_id,
                    )
                )
            ).scalar_one_or_none()
            if existing_unit is None:
                self.db.add(
                    UnitEntitlement(
                        learner_id=payment.learner_id,
                        version_id=payment.version_id,
                        unit_id=payment.unit_id,
                        payment_id=payment.id,
                    )
                )
            unit = await self.db.get(Unit, payment.unit_id)
            item_label = unit.title if unit else (version.title if version else "moduli")

        await enqueue_notice(
            self.db,
            user_id=payment.learner_id,
            type=NotificationType.ACCESS_GRANTED,
            title="Malipo yamethibitishwa",
            message=f'Sasa unaweza kusoma "{item_label}".',
            target_path=f"/versions/{payment.version_id}",
            dedupe_key=f"payment:{payment.id}:access",
        )
        await self.db.flush()

    # -------------------------------------------------------------- learner API

    async def create(
        self,
        actor: ActorProtocol,
        version_id: uuid.UUID,
        idempotency_key: str,
        *,
        unit_id: uuid.UUID | None = None,
    ) -> tuple[PaymentDTO, bool]:
        """Start a purchase (full bundle or individual module). Returns (payment, created)."""
        ensure_roles(actor, (UserRole.LEARNER,))
        learner_id = actor.id
        existing = await self._by_key(learner_id, idempotency_key)
        if existing is not None:
            if existing.version_id != version_id or existing.unit_id != unit_id:
                raise AppError(
                    status_code=status.HTTP_409_CONFLICT,
                    code=ErrorCode.CONFLICT,
                    message="This Idempotency-Key was used for another course or module.",
                )
            if existing.status == PaymentStatus.PENDING and existing.provider_reference is None:
                await self._open_checkout(existing, actor)
            return PaymentDTO.model_validate(existing), False

        version = await get_version_or_404(self.db, version_id)
        await ensure_version_visible(self.db, actor, version)
        if await get_enrollment(self.db, version.id, actor) is not None:
            raise AppError(
                status_code=status.HTTP_409_CONFLICT,
                code=ErrorCode.ALREADY_OWNED,
                message="You already have access to this version.",
            )
        if version.status != VersionStatus.PUBLISHED:
            raise AppError(
                status_code=status.HTTP_400_BAD_REQUEST,
                code=ErrorCode.INVALID_OPERATION,
                message="This version is not open for purchase.",
            )

        if unit_id is None:
            if version.access_type != AccessType.PAID:
                raise AppError(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    code=ErrorCode.INVALID_OPERATION,
                    message="This version is free; enrol instead.",
                )
            amount_tzs = version.price_tzs
        else:
            unit = await self.db.get(Unit, unit_id)
            if unit is None or unit.version_id != version.id:
                raise AppError(
                    status_code=status.HTTP_404_NOT_FOUND,
                    code=ErrorCode.NOT_FOUND,
                    message="Module not found in this course version.",
                )
            if unit.price_tzs is None or unit.price_tzs < 500:
                raise AppError(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    code=ErrorCode.INVALID_OPERATION,
                    message="This module is not sold separately; purchase the full course instead.",
                )
            already_unit = (
                await self.db.execute(
                    select(UnitEntitlement).where(
                        UnitEntitlement.learner_id == learner_id,
                        UnitEntitlement.unit_id == unit.id,
                    )
                )
            ).scalar_one_or_none()
            if already_unit is not None:
                raise AppError(
                    status_code=status.HTTP_409_CONFLICT,
                    code=ErrorCode.ALREADY_OWNED,
                    message="You already own this module.",
                )
            amount_tzs = unit.price_tzs

        payment_id = uuid.uuid4()
        payment = Payment(
            id=payment_id,
            learner_id=learner_id,
            version_id=version.id,
            unit_id=unit_id,
            amount_tzs=amount_tzs,
            currency="TZS",
            status=PaymentStatus.PENDING,
            idempotency_key=idempotency_key,
            provider_idempotency_key=provider_idempotency_key(payment_id),
        )
        self.db.add(payment)
        try:
            await self.db.flush()
        except IntegrityError:
            await self.db.rollback()
            raced = await self._by_key(learner_id, idempotency_key)
            if raced is None:
                raise
            return PaymentDTO.model_validate(raced), False
        # Store the pending payment before calling the provider (recoverable on outage).
        await self.db.commit()
        await self._open_checkout(payment, actor)
        return PaymentDTO.model_validate(payment), True

    async def get(self, actor: ActorProtocol, payment_id: uuid.UUID) -> PaymentDTO:
        ensure_active_user(actor)
        payment = await self.db.get(Payment, payment_id)
        if payment is None or (
            actor.role != UserRole.SUPER_ADMIN and payment.learner_id != actor.id
        ):
            raise AppError(
                status_code=status.HTTP_404_NOT_FOUND,
                code=ErrorCode.NOT_FOUND,
                message="Payment not found.",
            )
        return PaymentDTO.model_validate(payment)

    async def list_all(
        self,
        actor: ActorProtocol,
        *,
        params: PageParams,
        status_filter: PaymentStatus | None = None,
        version_id: uuid.UUID | None = None,
    ) -> PaginatedResponse[PaymentDTO]:
        ensure_roles(actor, (UserRole.SUPER_ADMIN,))
        base = select(Payment)
        if status_filter is not None:
            base = base.where(Payment.status == status_filter)
        if version_id is not None:
            base = base.where(Payment.version_id == version_id)
        total = int(await self.db.scalar(select(func.count()).select_from(base.subquery())) or 0)
        rows = await self.db.execute(
            base.order_by(Payment.created_at.desc(), Payment.id)
            .offset(params.offset)
            .limit(params.page_size)
        )
        items = [PaymentDTO.model_validate(row) for row in rows.scalars().all()]
        return paginate(items, total=total, params=params)

    # ----------------------------------------------------------------- webhook

    async def _record_event(self, event_id: str, event_type: str) -> PaymentEvent | None:
        """Insert the event row once; None if this event `id` was already received."""
        values = {
            "id": uuid.uuid4(),
            "provider_event_id": event_id[:100],
            "event_type": event_type[:50],
            "outcome": "received",
            "received_at": utc_now(),
        }
        dialect = self.db.get_bind().dialect.name
        if dialect in ("postgresql", "sqlite"):
            insert = postgresql.insert if dialect == "postgresql" else sqlite.insert
            result = await self.db.execute(
                insert(PaymentEvent)
                .values(**values)
                .on_conflict_do_nothing(index_elements=["provider_event_id"])
            )
            if not result.rowcount:  # type: ignore[attr-defined]
                return None
        else:  # pragma: no cover - other dialects
            if await self.db.scalar(
                select(PaymentEvent.id).where(PaymentEvent.provider_event_id == event_id)
            ):
                return None
            self.db.add(PaymentEvent(**values))
            await self.db.flush()
        return await self.db.get(PaymentEvent, values["id"])

    async def _locate(self, data: Mapping[str, Any]) -> tuple[Payment | None, str]:
        """Find the payment an event refers to: our `metadata.payment_id`, else Snippe's
        reference. If both are present they must agree."""
        reference = data.get("reference")
        reference = reference if isinstance(reference, str) else None
        metadata = data.get("metadata")
        raw_id = metadata.get("payment_id") if isinstance(metadata, dict) else None
        by_metadata: Payment | None = None
        if isinstance(raw_id, str):
            try:
                by_metadata = await self._locked(uuid.UUID(raw_id))
            except ValueError:
                by_metadata = None
        by_reference: Payment | None = None
        if reference:
            found = (
                await self.db.execute(
                    select(Payment.id).where(
                        (Payment.provider_reference == reference)
                        | (Payment.provider_payment_reference == reference)
                    )
                )
            ).scalar_one_or_none()
            if found is not None:
                by_reference = await self._locked(found)
        if by_metadata and by_reference and by_metadata.id != by_reference.id:
            return by_metadata, "reference_mismatch"
        if (
            by_metadata is not None
            and reference
            and by_metadata.provider_payment_reference not in (None, reference)
        ):
            return by_metadata, "reference_mismatch"
        return by_metadata or by_reference, "ok"

    async def _locked(self, payment_id: uuid.UUID) -> Payment | None:
        result = await self.db.execute(
            select(Payment)
            .where(Payment.id == payment_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return result.scalar_one_or_none()

    async def handle_webhook(
        self, raw_body: bytes, timestamp: str | None, signature: str | None
    ) -> str:
        """Verify, deduplicate and apply one Snippe event. Returns a short outcome label."""
        try:
            verify_webhook(
                raw_body,
                timestamp,
                signature,
                self.settings.snippe_webhook_secret,
                tolerance_seconds=self.settings.snippe_webhook_tolerance_seconds,
            )
        except WebhookVerificationError as exc:
            raise AppError(
                status_code=status.HTTP_401_UNAUTHORIZED,
                code=ErrorCode.INVALID_SIGNATURE,
                message="Webhook verification failed.",
            ) from exc

        try:
            event = json.loads(raw_body)
        except ValueError as exc:
            raise AppError(
                status_code=status.HTTP_400_BAD_REQUEST,
                code=ErrorCode.INVALID_OPERATION,
                message="Webhook body is not JSON.",
            ) from exc
        event_id, event_type = event.get("id"), event.get("type")
        data = event.get("data")
        if not isinstance(event_id, str) or not isinstance(event_type, str):
            raise AppError(
                status_code=status.HTTP_400_BAD_REQUEST,
                code=ErrorCode.INVALID_OPERATION,
                message="Webhook event needs an id and a type.",
            )
        record = await self._record_event(event_id, event_type)
        if record is None:
            return "duplicate"
        if not isinstance(data, dict) or not event_type.startswith("payment."):
            record.outcome = "ignored"
            return "ignored"

        payment, located = await self._locate(data)
        record.payment_id = payment.id if payment else None
        if payment is None:
            record.outcome = "unknown_payment"
            return "ignored"
        if located != "ok":
            record.outcome = located
            logger.warning("Snippe event %s: reference does not match its payment", event_id)
            return "rejected"

        if event_type == "payment.completed":
            amount = data.get("amount")
            value = amount.get("value") if isinstance(amount, dict) else None
            currency = amount.get("currency") if isinstance(amount, dict) else None
            if value != payment.amount_tzs or currency != payment.currency:
                record.outcome = "amount_mismatch"
                logger.warning("Snippe event %s: amount or currency mismatch", event_id)
                if payment.status == PaymentStatus.PENDING:
                    payment.status = PaymentStatus.FAILED
                    payment.failure_reason = "amount_mismatch"
                return "rejected"
            if payment.status == PaymentStatus.SUCCEEDED:
                record.outcome = "already_succeeded"
                return "processed"
            if payment.failure_reason == "amount_mismatch":
                record.outcome = "blocked_after_mismatch"
                return "rejected"
            reference = data.get("reference")
            await self._grant(payment, reference if isinstance(reference, str) else None)
            record.outcome = "succeeded"
            return "processed"

        closed = _CLOSED_EVENTS.get(event_type)
        if closed is not None and payment.status == PaymentStatus.PENDING:
            payment.status = closed
            payment.failure_reason = event_type.removeprefix("payment.")
            record.outcome = closed.value
            return "processed"
        record.outcome = "ignored"
        return "ignored"

    # ---------------------------------------------------------- reconciliation

    async def reconcile_pending(self) -> dict[str, int]:
        """Settle pending payments by asking Snippe directly (webhooks can be missed).

        Run it periodically (scripts/reconcile_payments.py). A provider outage leaves the
        payment pending for the next run.
        """
        counts = {"succeeded": 0, "cancelled": 0, "failed": 0, "unchanged": 0}
        now = utc_now()
        stale_after = timedelta(seconds=self.settings.payment_session_expires_seconds)
        pending_ids = (
            (
                await self.db.execute(
                    select(Payment.id).where(Payment.status == PaymentStatus.PENDING)
                )
            )
            .scalars()
            .all()
        )
        for payment_id in pending_ids:
            payment = await self._locked(payment_id)
            if payment is None or payment.status != PaymentStatus.PENDING:
                continue
            if payment.provider_reference is None:
                # Checkout never opened (provider outage) and the learner did not retry.
                if now - as_utc(payment.created_at) > stale_after:
                    payment.status = PaymentStatus.FAILED
                    payment.failure_reason = "checkout_not_created"
                    counts["failed"] += 1
                else:
                    counts["unchanged"] += 1
                continue
            try:
                session = await self.provider.get_session(payment.provider_reference)
            except (ProviderUnavailableError, ProviderRejectedError):
                counts["unchanged"] += 1
                continue
            if session.status == "completed":
                if session.amount == payment.amount_tzs and session.currency == payment.currency:
                    await self._grant(payment, None)
                    counts["succeeded"] += 1
                else:
                    payment.status = PaymentStatus.FAILED
                    payment.failure_reason = "amount_mismatch"
                    counts["failed"] += 1
            elif session.status in _CLOSED_SESSIONS:
                payment.status = _CLOSED_SESSIONS[session.status]
                payment.failure_reason = f"session_{session.status}"
                counts["cancelled"] += 1
            else:
                counts["unchanged"] += 1
        await self.db.flush()
        return counts
