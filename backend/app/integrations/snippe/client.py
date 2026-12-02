"""Snippe adapter (API version 2026-01-25): hosted checkout sessions and webhook verification.

Only documented fields are used (see the `snippe-integration` skill / snippe.sh docs). The
service talks to the `PaymentProvider` protocol, so tests use a fake and no real key is needed.
"""

from __future__ import annotations

import hashlib
import hmac
import time
from dataclasses import dataclass
from typing import Annotated, Any, Protocol

import httpx
from fastapi import Depends

from app.core.config import Settings, get_settings


class ProviderUnavailableError(Exception):
    """Timeout, network failure, 5xx or 429: safe to retry later (the payment stays pending)."""


class ProviderRejectedError(Exception):
    """A 4xx answer other than 429: the request itself was refused."""


class WebhookVerificationError(Exception):
    pass


@dataclass(slots=True)
class CheckoutSession:
    reference: str
    status: str  # pending | active | completed | expired | cancelled
    amount: int | None
    currency: str | None
    checkout_url: str | None


class PaymentProvider(Protocol):
    async def create_session(
        self,
        *,
        amount: int,
        description: str,
        customer: dict[str, str],
        metadata: dict[str, str],
        idempotency_key: str,
        webhook_url: str | None,
        redirect_url: str | None,
        expires_in: int,
    ) -> CheckoutSession: ...

    async def get_session(self, reference: str) -> CheckoutSession: ...


def _session_from(data: dict[str, Any]) -> CheckoutSession:
    amount = data.get("amount")
    return CheckoutSession(
        reference=str(data["reference"]),
        status=str(data.get("status", "")),
        amount=amount if isinstance(amount, int) else None,
        currency=data.get("currency"),
        checkout_url=data.get("checkout_url"),
    )


class SnippeClient:
    """Calls Snippe with the server-side API key. Never logs the key or request bodies."""

    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None):
        self._settings = settings
        self._transport = transport

    def _client(self) -> httpx.AsyncClient:
        if not self._settings.snippe_api_key:
            raise ProviderUnavailableError("Snippe API key is not configured.")
        return httpx.AsyncClient(
            base_url=self._settings.snippe_base_url,
            timeout=self._settings.snippe_timeout_seconds,
            transport=self._transport,
            headers={"Authorization": f"Bearer {self._settings.snippe_api_key}"},
        )

    async def _request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        try:
            async with self._client() as client:
                response = await client.request(method, path, **kwargs)
        except httpx.HTTPError as exc:
            raise ProviderUnavailableError("Snippe could not be reached.") from exc
        if response.status_code == 429 or response.status_code >= 500:
            raise ProviderUnavailableError(f"Snippe answered {response.status_code}.")
        if response.status_code >= 400:
            raise ProviderRejectedError(f"Snippe rejected the request ({response.status_code}).")
        body = response.json()
        data = body.get("data") if isinstance(body, dict) else None
        if not isinstance(data, dict) or "reference" not in data:
            raise ProviderUnavailableError("Unexpected Snippe response shape.")
        return data

    async def create_session(
        self,
        *,
        amount: int,
        description: str,
        customer: dict[str, str],
        metadata: dict[str, str],
        idempotency_key: str,
        webhook_url: str | None,
        redirect_url: str | None,
        expires_in: int,
    ) -> CheckoutSession:
        if len(idempotency_key) > 30:  # Snippe answers PAY_001 for longer keys
            raise ValueError("Snippe idempotency keys must be at most 30 characters.")
        payload: dict[str, Any] = {
            "amount": amount,
            "currency": "TZS",
            "customer": customer,
            "description": description[:200],
            "metadata": metadata,
            "expires_in": expires_in,
        }
        if webhook_url:
            payload["webhook_url"] = webhook_url
        if redirect_url:
            payload["redirect_url"] = redirect_url
        data = await self._request(
            "POST",
            "/api/v1/sessions",
            json=payload,
            headers={"Idempotency-Key": idempotency_key},
        )
        return _session_from(data)

    async def get_session(self, reference: str) -> CheckoutSession:
        return _session_from(await self._request("GET", f"/api/v1/sessions/{reference}"))


def get_payment_provider(settings: Annotated[Settings, Depends(get_settings)]) -> PaymentProvider:
    return SnippeClient(settings)


def verify_webhook(
    raw_body: bytes,
    timestamp: str | None,
    signature: str | None,
    secret: str,
    *,
    tolerance_seconds: int = 300,
    now: float | None = None,
) -> None:
    """Check `hex(HMAC-SHA256(secret, "{timestamp}.{raw_body}"))` on the bytes as received,
    in constant time, and reject timestamps more than `tolerance_seconds` away from now."""
    if not secret:
        raise WebhookVerificationError("Webhook secret is not configured.")
    if not timestamp or not signature:
        raise WebhookVerificationError("Missing webhook signature headers.")
    try:
        sent_at = int(timestamp)
    except ValueError as exc:
        raise WebhookVerificationError("Invalid webhook timestamp.") from exc
    current = time.time() if now is None else now
    if abs(current - sent_at) > tolerance_seconds:
        raise WebhookVerificationError("Webhook timestamp is outside the allowed window.")
    message = timestamp.encode() + b"." + raw_body
    expected = hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature.strip().lower()):
        raise WebhookVerificationError("Invalid webhook signature.")
