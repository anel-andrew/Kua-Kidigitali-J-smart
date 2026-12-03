"""Staff roster views (BE-08 `GET /versions/{id}/learners[/{learner_id}]`) and reading a
course's tutors. Every person and course here is invented."""

from __future__ import annotations

from httpx import AsyncClient

from tests.conftest import Person
from tests.test_assessment_slice import add_assessment, enroll, mcq, setup_course, submit
from tests.test_course_slice import API, ok, published_course


async def test_roster_lists_enrolled_learners_for_course_staff_only(
    client: AsyncClient, people: dict[str, Person]
) -> None:
    tutor, learner = people["tutor"], people["learner"]
    version, units = await published_course(client, tutor, [("Somo la kwanza", True)])
    path = f"{API}/versions/{version['id']}/learners"

    empty = ok(await client.get(path, headers=tutor.headers))
    assert empty == {"items": [], "total": 0, "page": 1, "page_size": 20}

    await enroll(client, learner, version["id"])
    ok(await client.post(f"{API}/units/{units[0]['id']}/complete", headers=learner.headers))

    roster = ok(await client.get(path, headers=tutor.headers))
    assert roster["total"] == 1
    entry = roster["items"][0]
    assert entry["user"]["id"] == str(learner.id)
    assert "password_hash" not in entry["user"]
    assert entry["enrollment"]["version_id"] == version["id"]
    assert entry["enrollment"]["progress_percent"] > 0

    # The admin sees it; a tutor of another course, and learners, do not.
    assert ok(await client.get(path, headers=people["admin"].headers))["total"] == 1
    assert (await client.get(path, headers=people["tutor2"].headers)).status_code == 403
    assert (await client.get(path, headers=learner.headers)).status_code == 403
    assert (await client.get(path)).status_code == 401
    missing = f"{API}/versions/00000000-0000-0000-0000-000000000000/learners"
    assert (await client.get(missing, headers=tutor.headers)).status_code == 404


async def test_learner_detail_shows_that_learners_units_and_attempts(
    client: AsyncClient, people: dict[str, Person]
) -> None:
    tutor, learner, other = people["tutor"], people["learner"], people["learner2"]
    version, units = await setup_course(client, people)
    assessment = await add_assessment(client, tutor, units[0]["id"], mcq())
    await enroll(client, other, version["id"])
    view = ok(await client.get(f"{API}/assessments/{assessment['id']}", headers=learner.headers))
    picked = [
        {"question_id": question["id"], "option_ids": [question["options"][0]["id"]]}
        for question in view["questions"]
    ]
    ok(await submit(client, learner, view, answers=picked), 201)
    path = f"{API}/versions/{version['id']}/learners"

    detail = ok(await client.get(f"{path}/{learner.id}", headers=tutor.headers))
    assert detail["user"]["id"] == str(learner.id)
    assert detail["enrollment"]["learner_id"] == str(learner.id)
    assert [unit["id"] for unit in detail["units"]] == [unit["id"] for unit in units]
    assert detail["units"][0]["locked"] is False
    assert len(detail["submissions"]) == 1
    assert detail["submissions"][0]["learner_id"] == str(learner.id)

    # Another learner on the same roster has no attempts, and never sees this one's.
    assert ok(await client.get(f"{path}/{other.id}", headers=tutor.headers))["submissions"] == []
    assert (await client.get(f"{path}/{learner.id}", headers=other.headers)).status_code == 403
    assert (await client.get(f"{path}/{learner.id}", headers=learner.headers)).status_code == 403
    assert (
        await client.get(f"{path}/{learner.id}", headers=people["tutor2"].headers)
    ).status_code == 403
    # Someone who is not enrolled here answers 404, like an unknown learner.
    assert (await client.get(f"{path}/{tutor.id}", headers=tutor.headers)).status_code == 404


async def test_course_tutors_can_be_read_by_course_staff(
    client: AsyncClient, people: dict[str, Person]
) -> None:
    admin, tutor, tutor2 = people["admin"], people["tutor"], people["tutor2"]
    version, _units = await setup_course(client, people)
    path = f"{API}/courses/{version['course_id']}/tutors"

    assigned = ok(await client.get(path, headers=tutor.headers))
    assert [user["id"] for user in assigned] == [str(tutor.id)]
    assert (await client.get(path, headers=tutor2.headers)).status_code == 403
    assert (await client.get(path, headers=people["learner"].headers)).status_code == 403

    ok(
        await client.put(
            path, json={"tutor_ids": [str(tutor.id), str(tutor2.id)]}, headers=admin.headers
        )
    )
    both = ok(await client.get(path, headers=admin.headers))
    assert {user["id"] for user in both} == {str(tutor.id), str(tutor2.id)}
    assert ok(await client.get(path, headers=tutor2.headers)) == both
    missing = f"{API}/courses/00000000-0000-0000-0000-000000000000/tutors"
    assert (await client.get(missing, headers=admin.headers)).status_code == 404


async def test_roster_follows_assignment_changes_and_other_versions(
    client: AsyncClient, people: dict[str, Person]
) -> None:
    admin, tutor, learner, other = (
        people["admin"],
        people["tutor"],
        people["learner"],
        people["learner2"],
    )
    version, _units = await setup_course(client, people)
    elsewhere, _ = await published_course(client, tutor, [("Somo jingine", True)])
    await enroll(client, other, elsewhere["id"])
    path = f"{API}/versions/{version['id']}/learners"

    # A learner of a different course is not on this roster and answers 404 by ID.
    roster = ok(await client.get(path, headers=tutor.headers))
    assert [entry["user"]["id"] for entry in roster["items"]] == [str(learner.id)]
    assert (await client.get(f"{path}/{other.id}", headers=tutor.headers)).status_code == 404

    # Pages are bounded and report the full total.
    await enroll(client, other, version["id"])
    first = ok(await client.get(f"{path}?page_size=1", headers=tutor.headers))
    second = ok(await client.get(f"{path}?page_size=1&page=2", headers=tutor.headers))
    assert first["total"] == second["total"] == 2
    assert len(first["items"]) == len(second["items"]) == 1
    assert first["items"][0]["user"]["id"] != second["items"][0]["user"]["id"]

    # Once the admin removes the tutor from the course, the roster and the record are closed.
    tutors = f"{API}/courses/{version['course_id']}/tutors"
    ok(await client.put(tutors, json={"tutor_ids": []}, headers=admin.headers))
    assert (await client.get(path, headers=tutor.headers)).status_code == 403
    assert (await client.get(f"{path}/{learner.id}", headers=tutor.headers)).status_code == 403
    assert (await client.get(tutors, headers=tutor.headers)).status_code == 403
