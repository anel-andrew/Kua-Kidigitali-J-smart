"""Slice 5 (Versioning, BE-02 editions) acceptance tests: unique edition numbers under
concurrency, separate purchase per edition, and history kept by earlier editions.
Synthetic data only."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from httpx import AsyncClient

from app.core.config import Settings
from app.integrations.snippe.client import get_payment_provider
from tests.conftest import Person
from tests.test_assessment_slice import add_assessment, answers, enroll, mcq, submit
from tests.test_course_slice import API, add_text_resource, add_unit, ok, published_course
from tests.test_payment_slice import SECRET, FakeSnippe, buy, deliver, event_body


async def new_edition(
    client: AsyncClient, staff: Person, course_id: str, **fields: Any
) -> dict[str, Any]:
    """Create the next edition, fill it with one unit, and publish it."""
    version = ok(
        await client.post(f"{API}/courses/{course_id}/versions", headers=staff.headers), 201
    )
    ok(
        await client.patch(
            f"{API}/versions/{version['id']}",
            json={"title": "Toleo jipya", **fields},
            headers=staff.headers,
        )
    )
    unit = await add_unit(client, staff, version["id"], "Somo jipya")
    await add_text_resource(client, staff, unit["id"])
    return ok(await client.post(f"{API}/versions/{version['id']}/publish", headers=staff.headers))


async def test_concurrent_edition_creation_gives_unique_numbers(
    client: AsyncClient, people: dict[str, Person], test_settings: Settings
) -> None:
    if test_settings.database_url.startswith("sqlite"):
        pytest.skip("needs PostgreSQL: concurrent sessions require separate connections")
    tutor = people["tutor"]
    v1, _units = await published_course(client, tutor, [("Somo", True)])
    url = f"{API}/courses/{v1['course_id']}/versions"
    results = await asyncio.gather(*(client.post(url, headers=tutor.headers) for _ in range(4)))
    assert [res.status_code for res in results] == [201] * 4, [res.text for res in results]
    assert sorted(res.json()["version_number"] for res in results) == [2, 3, 4, 5]


async def test_paid_edition_is_bought_separately_at_its_own_price(
    client: AsyncClient, people: dict[str, Person], test_settings: Settings
) -> None:
    fake = FakeSnippe()
    test_settings.snippe_webhook_secret = SECRET
    client._transport.app.dependency_overrides[get_payment_provider] = lambda: fake  # type: ignore[attr-defined]
    tutor, learner = people["tutor"], people["learner"]

    v1, _units = await published_course(
        client, tutor, [("Somo", True)], access_type="paid", price_tzs=15_000
    )
    first = ok(await buy(client, learner, v1["id"]), 201)
    ok(await deliver(client, event_body(first)))

    v2 = await new_edition(client, tutor, v1["course_id"], access_type="paid", price_tzs=25_000)
    assert v2["price_tzs"] == 25_000
    v2_view = ok(await client.get(f"{API}/versions/{v2['id']}", headers=learner.headers))
    assert v2_view["owned"] is False
    units = ok(await client.get(f"{API}/versions/{v2['id']}/units", headers=tutor.headers))
    locked_out = await client.get(
        f"{API}/units/{units[0]['id']}/resources", headers=learner.headers
    )
    assert locked_out.status_code == 403

    second = ok(await buy(client, learner, v2["id"], key="toleo-2"), 201)
    assert second["amount_tzs"] == 25_000
    assert fake.calls[-1]["amount"] == 25_000
    ok(await deliver(client, event_body(second, amount=25_000, reference="pi_test_2")))
    assert ok(await client.get(f"{API}/versions/{v2['id']}", headers=learner.headers))["owned"]
    assert ok(await client.get(f"{API}/versions/{v1['id']}", headers=learner.headers))["owned"]


async def test_earlier_edition_keeps_access_progress_and_grades(
    client: AsyncClient, people: dict[str, Person]
) -> None:
    tutor, learner = people["tutor"], people["learner"]
    v1, units = await published_course(client, tutor, [("Somo la kwanza", True)])
    await enroll(client, learner, v1["id"])
    quiz = await add_assessment(client, tutor, units[0]["id"], mcq())
    sub = ok(await submit(client, learner, quiz, answers=answers(quiz, ["A"], [])), 201)
    done = ok(await client.post(f"{API}/units/{units[0]['id']}/complete", headers=learner.headers))
    assert done["status"] == "completed"
    assert done["grade_percent"] == 66.67

    v2 = await new_edition(client, tutor, v1["course_id"])
    ok(await client.post(f"{API}/versions/{v1['id']}/archive", headers=tutor.headers))
    notices = ok(await client.get(f"{API}/notifications", headers=learner.headers))["items"]
    assert [n["type"] for n in notices] == ["new_version"]

    # The archived edition keeps its learner's access, completion, grade and submissions.
    kept = ok(await client.get(f"{API}/versions/{v1['id']}/units", headers=learner.headers))
    assert kept[0]["completed"] is True
    ok(await client.get(f"{API}/units/{units[0]['id']}/resources", headers=learner.headers))
    ok(await client.get(f"{API}/submissions/{sub['id']}", headers=learner.headers))
    # Archived editions are frozen for staff edits.
    frozen = await client.patch(
        f"{API}/versions/{v1['id']}", json={"title": "Badilisha"}, headers=tutor.headers
    )
    assert frozen.status_code == 400

    # The new edition has its own, separate enrollment, progress and grade.
    assert (
        ok(await client.get(f"{API}/versions/{v2['id']}", headers=learner.headers))["owned"]
        is False
    )
    await enroll(client, learner, v2["id"])
    enrollments = ok(await client.get(f"{API}/me/enrollments", headers=learner.headers))["items"]
    by_version = {item["version_id"]: item for item in enrollments}
    assert by_version[v1["id"]]["status"] == "completed"
    assert by_version[v1["id"]]["grade_percent"] == 66.67
    assert by_version[v2["id"]]["status"] == "active"
    assert by_version[v2["id"]]["progress_percent"] == 0
    assert by_version[v2["id"]]["grade_percent"] is None
    new_units = ok(await client.get(f"{API}/versions/{v2['id']}/units", headers=learner.headers))
    assert [unit["completed"] for unit in new_units] == [False]
    grades = ok(await client.get(f"{API}/me/grades", headers=learner.headers))["items"]
    assert {entry["version_id"]: entry["grade_percent"] for entry in grades} == {
        v1["id"]: 66.67,
        v2["id"]: None,
    }
