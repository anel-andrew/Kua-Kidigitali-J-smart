"""Slice 4 (Payment, BE-09) acceptance tests with a fake Snippe provider and real HMAC-signed
webhooks. No real keys or network calls; synthetic data only."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
import uuid
from typing import Any

import pytest
from httpx import AsyncClient, Response
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.errors import ErrorCode
from app.integrations.snippe.client import (
    CheckoutSession,
    ProviderUnavailableError,
    get_payment_provider,
)
from app.modules.payments.service import PaymentService
from tests.conftest import Person
from tests.test_course_slice import API, error_code, ok, published_course

SECRET = "test-only-webhook-secret"
PRICE = 15_000


class FakeSnippe:
    """Stands in for Snippe's hosted-checkout API (documented fields only)."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.sessions: dict[str, CheckoutSession] = {}
        self.down = False

    async def create_session(self, **kwargs: Any) -> CheckoutSession:
        if self.down:
            raise ProviderUnavailableError("simulated outage")
        self.calls.append(kwargs)
        reference = f"sess_{len(self.calls)}"
        session = CheckoutSession(
            reference=reference,
            status="pending",
            amount=kwargs["amount"],
            currency="TZS",
            checkout_url=f"https://snippe.me/checkout/{reference}",
        )
        self.sessions[reference] = session
        return session

    async def get_session(self, reference: str) -> CheckoutSession:
        if self.down:
            raise ProviderUnavailableError("simulated outage")
        return self.sessions[reference]


@pytest.fixture
def snippe(client: AsyncClient, test_settings: Settings) -> FakeSnippe:
    fake = FakeSnippe()
    test_settings.snippe_webhook_secret = SECRET
    client._transport.app.dependency_overrides[get_payment_provider] = lambda: fake  # type: ignore[attr-defined]
    return fake


def signed(body: bytes, *, timestamp: int | None = None, secret: str = SECRET) -> dict[str, str]:
    ts = str(timestamp if timestamp is not None else int(time.time()))
    signature = hmac.new(secret.encode(), ts.encode() + b"." + body, hashlib.sha256).hexdigest()
    return {
        "Content-Type": "application/json",
        "X-Webhook-Timestamp": ts,
        "X-Webhook-Signature": signature,
        "X-Webhook-Event": "payment.completed",
    }


def event_body(
    payment: dict[str, Any],
    *,
    type: str = "payment.completed",
    amount: int = PRICE,
    currency: str = "TZS",
    reference: str = "pi_test_1",
    event_id: str | None = None,
) -> bytes:
    event = {
        "id": event_id or f"evt_{uuid.uuid4().hex}",
        "type": type,
        "api_version": "2026-01-25",
        "created_at": "2026-12-02T10:30:00Z",
        "data": {
            "reference": reference,
            "status": type.removeprefix("payment."),
            "amount": {"value": amount, "currency": currency},
            "metadata": {"payment_id": payment["id"]},
        },
    }
    return json.dumps(event, separators=(",", ":")).encode()


async def deliver(client: AsyncClient, body: bytes, **kwargs: Any) -> Response:
    return await client.post(
        f"{API}/payments/snippe/webhook", content=body, headers=signed(body, **kwargs)
    )


async def paid_version(client: AsyncClient, people: dict[str, Person]) -> dict[str, Any]:
    version, _units = await published_course(
        client, people["tutor"], [("Somo", True)], access_type="paid", price_tzs=PRICE
    )
    return version


async def buy(
    client: AsyncClient, learner: Person, version_id: str, key: str = "nunua-1"
) -> Response:
    return await client.post(
        f"{API}/payments",
        json={"version_id": version_id},
        headers={**learner.headers, "Idempotency-Key": key},
    )


async def owned(client: AsyncClient, learner: Person, version_id: str) -> bool:
    res = ok(await client.get(f"{API}/versions/{version_id}", headers=learner.headers))
    return res["owned"]


# ----------------------------------------------------------------------------


async def test_only_a_verified_webhook_unlocks_and_access_is_permanent(
    client: AsyncClient, people: dict[str, Person], snippe: FakeSnippe
) -> None:
    learner = people["learner"]
    version = await paid_version(client, people)

    payment = ok(await buy(client, learner, version["id"]), 201)
    assert payment["status"] == "pending"
    assert payment["amount_tzs"] == PRICE
    assert payment["checkout_url"].startswith("https://snippe.me/checkout/")
    call = snippe.calls[0]
    assert call["amount"] == PRICE
    assert len(call["idempotency_key"]) <= 30
    assert call["idempotency_key"] != "nunua-1"  # the client's key is never forwarded
    assert call["metadata"] == {"payment_id": payment["id"]}

    replay = ok(await buy(client, learner, version["id"]), 200)
    assert replay["id"] == payment["id"]
    assert len(snippe.calls) == 1

    # Returning from checkout (the redirect) grants nothing.
    assert await owned(client, learner, version["id"]) is False
    enroll = await client.post(f"{API}/versions/{version['id']}/enroll", headers=learner.headers)
    assert error_code(enroll) == ErrorCode.PAYMENT_REQUIRED

    body = event_body(payment)
    assert ok(await deliver(client, body)) == {"status": "processed"}
    assert ok(await deliver(client, body)) == {"status": "duplicate"}
    paid = ok(await client.get(f"{API}/payments/{payment['id']}", headers=learner.headers))
    assert paid["status"] == "succeeded"
    assert paid["confirmed_at"] is not None
    assert await owned(client, learner, version["id"]) is True
    enrollments = ok(await client.get(f"{API}/me/enrollments", headers=learner.headers))
    assert enrollments["total"] == 1
    notices = ok(await client.get(f"{API}/notifications", headers=learner.headers))["items"]
    assert [n["type"] for n in notices] == ["access_granted"]

    again = await buy(client, learner, version["id"], key="nunua-2")
    assert again.status_code == 409
    assert error_code(again) == ErrorCode.ALREADY_OWNED
    assert len(snippe.calls) == 1  # no new charge

    ok(
        await client.patch(
            f"{API}/versions/{version['id']}",
            json={"price_tzs": 30_000},
            headers=people["tutor"].headers,
        )
    )
    assert await owned(client, learner, version["id"]) is True


async def test_bad_missing_old_or_reserialized_signatures_are_rejected(
    client: AsyncClient, people: dict[str, Person], snippe: FakeSnippe
) -> None:
    learner = people["learner"]
    version = await paid_version(client, people)
    payment = ok(await buy(client, learner, version["id"]), 201)
    body = event_body(payment)
    url = f"{API}/payments/snippe/webhook"

    wrong_secret = await client.post(url, content=body, headers=signed(body, secret="nope"))
    missing = await client.post(url, content=body, headers={"Content-Type": "application/json"})
    stale = await deliver(client, body, timestamp=int(time.time()) - 301)
    reserialized = json.dumps(json.loads(body), indent=2).encode()
    tampered = await client.post(url, content=reserialized, headers=signed(body))
    for res in (wrong_secret, missing, stale, tampered):
        assert res.status_code == 401, res.text
        assert error_code(res) == ErrorCode.INVALID_SIGNATURE

    current = ok(await client.get(f"{API}/payments/{payment['id']}", headers=learner.headers))
    assert current["status"] == "pending"
    assert await owned(client, learner, version["id"]) is False


async def test_amount_currency_or_reference_mismatch_never_unlocks(
    client: AsyncClient, people: dict[str, Person], snippe: FakeSnippe
) -> None:
    learner, other = people["learner"], people["learner2"]
    version = await paid_version(client, people)

    low = ok(await buy(client, learner, version["id"]), 201)
    assert ok(await deliver(client, event_body(low, amount=PRICE - 1))) == {"status": "rejected"}
    # Even a later correct-looking event cannot unlock a payment flagged for mismatch.
    assert ok(await deliver(client, event_body(low))) == {"status": "rejected"}
    flagged = ok(await client.get(f"{API}/payments/{low['id']}", headers=learner.headers))
    assert flagged["status"] == "failed"
    assert await owned(client, learner, version["id"]) is False

    usd = ok(await buy(client, other, version["id"]), 201)
    assert ok(await deliver(client, event_body(usd, currency="USD"))) == {"status": "rejected"}
    assert await owned(client, other, version["id"]) is False

    # Metadata names one payment but the Snippe reference belongs to another.
    first = ok(await buy(client, learner, version["id"], key="nunua-3"), 201)
    second = ok(await buy(client, other, version["id"], key="nunua-4"), 201)
    crossed = event_body(first, reference=second["provider_reference"])
    assert ok(await deliver(client, crossed)) == {"status": "rejected"}
    still = ok(await client.get(f"{API}/payments/{first['id']}", headers=learner.headers))
    assert still["status"] == "pending"
    assert await owned(client, learner, version["id"]) is False


async def test_provider_outage_is_recoverable_and_reconciled(
    client: AsyncClient,
    people: dict[str, Person],
    snippe: FakeSnippe,
    session_factory: async_sessionmaker[AsyncSession],
    test_settings: Settings,
) -> None:
    learner, admin = people["learner"], people["admin"]
    version = await paid_version(client, people)

    snippe.down = True
    outage = await buy(client, learner, version["id"])
    assert outage.status_code == 503
    assert error_code(outage) == ErrorCode.PROVIDER_UNAVAILABLE
    stored = ok(await client.get(f"{API}/payments?status=pending", headers=admin.headers))
    assert stored["total"] == 1  # the pending payment survived the outage

    snippe.down = False
    retried = ok(await buy(client, learner, version["id"]), 200)
    assert retried["checkout_url"] is not None
    assert retried["id"] == stored["items"][0]["id"]

    # The webhook never arrives; reconciliation asks Snippe and settles the payment.
    snippe.sessions[retried["provider_reference"]].status = "completed"
    async with session_factory() as session:
        counts = await PaymentService(session, test_settings, snippe).reconcile_pending()
        await session.commit()
    assert counts["succeeded"] == 1
    assert await owned(client, learner, version["id"]) is True

    # An expired checkout is closed without granting access.
    other = people["learner2"]
    expired = ok(await buy(client, other, version["id"]), 201)
    snippe.sessions[expired["provider_reference"]].status = "expired"
    async with session_factory() as session:
        counts = await PaymentService(session, test_settings, snippe).reconcile_pending()
        await session.commit()
    assert counts["cancelled"] == 1
    closed = ok(await client.get(f"{API}/payments/{expired['id']}", headers=other.headers))
    assert closed["status"] == "cancelled"
    assert await owned(client, other, version["id"]) is False


async def test_payment_roles_and_scope(
    client: AsyncClient, people: dict[str, Person], snippe: FakeSnippe
) -> None:
    learner = people["learner"]
    paid = await paid_version(client, people)
    free, _units = await published_course(client, people["tutor"], [("Bure", True)])

    free_buy = await buy(client, learner, free["id"])
    assert free_buy.status_code == 400
    tutor_buy = await buy(client, people["tutor"], paid["id"])
    assert tutor_buy.status_code == 403

    payment = ok(await buy(client, learner, paid["id"]), 201)
    other = await client.get(f"{API}/payments/{payment['id']}", headers=people["learner2"].headers)
    assert other.status_code == 404
    listing = await client.get(f"{API}/payments", headers=learner.headers)
    assert listing.status_code == 403
    admin_view = ok(
        await client.get(f"{API}/payments/{payment['id']}", headers=people["admin"].headers)
    )
    assert admin_view["learner_id"] == str(learner.id)

    failed = event_body(payment, type="payment.failed")
    assert ok(await deliver(client, failed)) == {"status": "processed"}
    closed = ok(await client.get(f"{API}/payments/{payment['id']}", headers=learner.headers))
    assert closed["status"] == "failed"
