"""Acceptance & security tests for Individual Module Purchases and Auto-Certificate PDFs."""

from __future__ import annotations

from httpx import AsyncClient

from app.core.config import Settings
from app.core.errors import ErrorCode
from tests.conftest import Person
from tests.test_course_slice import API, add_text_resource, add_unit, create_course, error_code, ok
from tests.test_payment_slice import FakeSnippe, event_body, signed, snippe  # noqa: F401


async def test_individual_module_purchase_and_isolation(
    client: AsyncClient,
    people: dict[str, Person],
    test_settings: Settings,
    snippe: FakeSnippe,  # noqa: F811
) -> None:
    tutor, learner, learner2 = people["tutor"], people["learner"], people["learner2"]

    version = await create_course(
        client, tutor, title="Digital Marketing", access_type="paid", price_tzs=35000
    )
    u1 = ok(
        await client.post(
            f"{API}/versions/{version['id']}/units",
            json={"title": "Moduli 1", "price_tzs": 5000},
            headers=tutor.headers,
        ),
        201,
    )
    u2 = ok(
        await client.post(
            f"{API}/versions/{version['id']}/units",
            json={"title": "Moduli 2", "price_tzs": 6000},
            headers=tutor.headers,
        ),
        201,
    )
    u3 = await add_unit(client, tutor, version["id"], "Moduli 3 (Bundle Only)")
    for unit in (u1, u2, u3):
        await add_text_resource(client, tutor, unit["id"])
    ok(await client.post(f"{API}/versions/{version['id']}/publish", headers=tutor.headers))

    # Public catalogue exposes per-module prices for "Lipia Moduli Hii Pekee".
    cat = ok(await client.get(f"{API}/courses"))
    outline = cat["items"][0]["public_outline"]
    assert [item["price_tzs"] for item in outline] == [5000, 6000, None]

    # Non-separable unit (price_tzs=None) cannot be purchased individually.
    not_separable = await client.post(
        f"{API}/payments",
        json={"version_id": version["id"], "unit_id": u3["id"]},
        headers={**learner.headers, "Idempotency-Key": "unit-3-nope"},
    )
    assert not_separable.status_code == 400

    # Start individual purchase for Moduli 2 (6,000 TZS, NOT the 35,000 TZS bundle).
    pay = ok(
        await client.post(
            f"{API}/payments",
            json={"version_id": version["id"], "unit_id": u2["id"]},
            headers={**learner.headers, "Idempotency-Key": "buy-unit-2"},
        ),
        201,
    )
    assert pay["amount_tzs"] == 6000
    assert pay["unit_id"] == u2["id"]
    assert pay["status"] == "pending"

    # Before verified webhook, module stays locked.
    assert (
        await client.get(f"{API}/units/{u2['id']}/resources", headers=learner.headers)
    ).status_code == 403

    # Verified Snippe webhook unlocks ONLY Moduli 2.
    body = event_body(pay, amount=6000, event_id="evt_mod_2_ok")
    hook = await client.post(f"{API}/payments/snippe/webhook", content=body, headers=signed(body))
    assert hook.status_code == 200

    # Learner can access Moduli 2, NOT Moduli 1 or 3, and learner2 still has no access.
    ok(await client.get(f"{API}/units/{u2['id']}/resources", headers=learner.headers))
    assert (
        await client.get(f"{API}/units/{u1['id']}/resources", headers=learner.headers)
    ).status_code == 403
    assert (
        await client.get(f"{API}/units/{u2['id']}/resources", headers=learner2.headers)
    ).status_code == 403

    # Units list shows owned=True, locked=False only for Moduli 2.
    units_view = ok(
        await client.get(f"{API}/versions/{version['id']}/units", headers=learner.headers)
    )
    assert [(u["owned"], u["locked"]) for u in units_view] == [
        (False, True),
        (True, False),
        (False, True),
    ]

    # Student dashboard lists individually purchased modules.
    ents = ok(await client.get(f"{API}/me/unit-entitlements", headers=learner.headers))
    assert ents["total"] == 1
    assert ents["items"][0]["unit_id"] == u2["id"]

    # Buying the same module again is rejected (409 ALREADY_OWNED).
    dup = await client.post(
        f"{API}/payments",
        json={"version_id": version["id"], "unit_id": u2["id"]},
        headers={**learner.headers, "Idempotency-Key": "buy-unit-2-again"},
    )
    assert dup.status_code == 409
    assert error_code(dup) == ErrorCode.ALREADY_OWNED


async def test_auto_certificate_pdf_issued_on_100_percent_completion(
    client: AsyncClient, people: dict[str, Person]
) -> None:
    tutor, learner, learner2 = people["tutor"], people["learner"], people["learner2"]

    version = await create_course(
        client, tutor, title="Kuweka Malengo ya Biashara", structure="standalone"
    )
    unit = await add_unit(client, tutor, version["id"], "Somo Pekee")
    await add_text_resource(client, tutor, unit["id"])
    ok(await client.post(f"{API}/versions/{version['id']}/publish", headers=tutor.headers))

    ok(await client.post(f"{API}/versions/{version['id']}/enroll", headers=learner.headers), 201)

    # Before completion: 0 certificates.
    before = ok(await client.get(f"{API}/me/certificates", headers=learner.headers))
    assert before["total"] == 0

    # Completing 100% of required units automatically generates the certificate.
    done = ok(await client.post(f"{API}/units/{unit['id']}/complete", headers=learner.headers))
    assert done["status"] == "completed"
    assert done["progress_percent"] == 100.0

    certs = ok(await client.get(f"{API}/me/certificates", headers=learner.headers))
    assert certs["total"] == 1
    cert = certs["items"][0]
    assert cert["course_title"] == "Kuweka Malengo ya Biashara"
    assert cert["certificate_code"].startswith("KK-")

    # Owner downloads a valid PDF; another learner gets 404.
    pdf_res = await client.get(f"{API}/certificates/{cert['id']}/download", headers=learner.headers)
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"] == "application/pdf"
    assert pdf_res.headers["x-content-type-options"] == "nosniff"
    assert pdf_res.content.startswith(b"%PDF-")

    stranger_dl = await client.get(
        f"{API}/certificates/{cert['id']}/download", headers=learner2.headers
    )
    assert stranger_dl.status_code == 404

    # Public verification endpoint confirms valid Certificate ID and rejects unknown codes.
    verified = ok(await client.get(f"{API}/certificates/verify/{cert['certificate_code']}"))
    assert verified["valid"] is True
    assert verified["certificate_code"] == cert["certificate_code"]
    assert verified["course_title"] == "Kuweka Malengo ya Biashara"

    bogus = await client.get(f"{API}/certificates/verify/KK-2026-DEADBEEF")
    assert bogus.status_code == 404
