"""Slice 3 (Assessment) acceptance tests: BE-05 assessments, BE-06 submissions and MCQ grading,
BE-07 review, BE-11 notifications, plus the D1/D2 grade and progress rules. Synthetic data only."""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import timedelta
from typing import Any

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.errors import ErrorCode
from app.database.base import utc_now
from app.modules.assessments.models import AssessmentRevision
from tests.conftest import Person
from tests.test_course_slice import (
    API,
    PDF_BYTES,
    add_text_resource,
    add_unit,
    create_course,
    error_code,
    ok,
    published_course,
    upload,
)


def mcq(**extra: Any) -> dict[str, Any]:
    """Q1 (2 points, single answer: A). Q2 (1 point, multiple answers: D and E)."""
    return {
        "type": "mcq",
        "title": "Jaribio la Excel",
        "questions": [
            {
                "text": "Swali la kwanza",
                "points": 2,
                "options": [{"text": "A", "correct": True}, {"text": "B"}],
            },
            {
                "text": "Swali la pili",
                "points": 1,
                "options": [
                    {"text": "C"},
                    {"text": "D", "correct": True},
                    {"text": "E", "correct": True},
                ],
            },
        ],
        **extra,
    }


def practical(**extra: Any) -> dict[str, Any]:
    return {
        "type": "practical",
        "title": "Tengeneza bajeti",
        "graded": True,
        "review_required": True,
        **extra,
    }


def option_ids(assessment: dict[str, Any], question: int) -> dict[str, str]:
    """Option text -> option ID for one question of a staff assessment view."""
    return {item["text"]: item["id"] for item in assessment["questions"][question]["options"]}


def answers(assessment: dict[str, Any], q1: list[str], q2: list[str]) -> list[dict[str, Any]]:
    first, second = option_ids(assessment, 0), option_ids(assessment, 1)
    return [
        {"question_id": assessment["questions"][0]["id"], "option_ids": [first[t] for t in q1]},
        {"question_id": assessment["questions"][1]["id"], "option_ids": [second[t] for t in q2]},
    ]


async def add_assessment(
    client: AsyncClient, staff: Person, unit_id: str, fields: dict[str, Any]
) -> dict[str, Any]:
    return ok(
        await client.post(f"{API}/units/{unit_id}/assessments", json=fields, headers=staff.headers),
        201,
    )


async def enroll(client: AsyncClient, learner: Person, version_id: str) -> dict[str, Any]:
    return ok(
        await client.post(f"{API}/versions/{version_id}/enroll", headers=learner.headers), 201
    )


async def submit(
    client: AsyncClient,
    learner: Person,
    assessment: dict[str, Any],
    *,
    key: str | None = None,
    revision_id: str | None = None,
    **body: Any,
) -> Response:
    payload = {"revision_id": revision_id or assessment["revision_id"], **body}
    headers = {**learner.headers, "Idempotency-Key": key or uuid.uuid4().hex}
    return await client.post(
        f"{API}/assessments/{assessment['id']}/submissions", json=payload, headers=headers
    )


async def setup_course(
    client: AsyncClient, people: dict[str, Person], units: list[tuple[str, bool]] | None = None
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    version, created = await published_course(
        client, people["tutor"], units or [("Somo la kwanza", True)]
    )
    await enroll(client, people["learner"], version["id"])
    return version, created


async def notifications(client: AsyncClient, person: Person) -> list[dict[str, Any]]:
    return ok(await client.get(f"{API}/notifications", headers=person.headers))["items"]


async def grade(client: AsyncClient, learner: Person) -> float | None:
    enrollments = ok(await client.get(f"{API}/me/enrollments", headers=learner.headers))
    return enrollments["items"][0]["grade_percent"]


# ---------------------------------------------------------------------- BE-05


async def test_learner_never_receives_correct_answers(
    client: AsyncClient, people: dict[str, Person]
) -> None:
    tutor, learner = people["tutor"], people["learner"]
    _version, units = await setup_course(client, people)
    created = await add_assessment(client, tutor, units[0]["id"], mcq())
    assert created["questions"][0]["correct_option_ids"] == [option_ids(created, 0)["A"]]
    assert len(created["questions"][1]["correct_option_ids"]) == 2

    sub = ok(await submit(client, learner, created, answers=answers(created, ["A"], ["D"])), 201)
    learner_views = [
        ok(await client.get(f"{API}/units/{units[0]['id']}/assessments", headers=learner.headers)),
        ok(await client.get(f"{API}/assessments/{created['id']}", headers=learner.headers)),
        ok(await client.get(f"{API}/me/assessments", headers=learner.headers)),
        ok(await client.get(f"{API}/submissions/{sub['id']}", headers=learner.headers)),
    ]
    for view in learner_views:
        assert '"correct' not in json.dumps(view)

    single = learner_views[1]
    assert [q["selection_mode"] for q in single["questions"]] == ["single", "multiple"]
    assert single["revision_id"] == created["revision_id"]
    assert single["can_submit"] is True
    assert learner_views[3]["review"] is None


async def test_assessment_settings_validation(
    client: AsyncClient, people: dict[str, Person]
) -> None:
    tutor = people["tutor"]
    _version, units = await setup_course(client, people)
    url = f"{API}/units/{units[0]['id']}/assessments"
    cases = [
        (mcq(pass_mark=120), "pass_mark"),
        (mcq(max_attempts=0), "max_attempts"),
        ({**mcq(), "questions": []}, "questions"),
        ({"type": "practical", "title": "P", "pass_mark": 50}, "pass_mark"),
        ({"type": "practical", "title": "P", "graded": True}, "review_required"),
        ({"type": "exercise", "title": "Zoezi", "graded": True}, "graded"),
        (mcq(deadline=(utc_now() - timedelta(days=1)).isoformat()), "deadline"),
    ]
    for payload, field in cases:
        res = await client.post(url, json=payload, headers=tutor.headers)
        assert res.status_code == 422, (payload, res.text)
        assert field in json.dumps(res.json()["error"]["field_errors"]), res.text

    no_correct = mcq()
    no_correct["questions"][0]["options"] = [{"text": "A"}, {"text": "B"}]
    res = await client.post(url, json=no_correct, headers=tutor.headers)
    assert "questions.0.options" in res.json()["error"]["field_errors"]

    # Learners and unassigned tutors cannot create assessments.
    for person in (people["learner"], people["tutor2"]):
        denied = await client.post(url, json=mcq(), headers=person.headers)
        assert denied.status_code == 403


# ---------------------------------------------------------------------- BE-06


async def test_mcq_exact_set_scoring_and_foreign_ids_rejected(
    client: AsyncClient, people: dict[str, Person]
) -> None:
    tutor, learner = people["tutor"], people["learner"]
    _version, units = await setup_course(client, people)
    quiz = await add_assessment(client, tutor, units[0]["id"], mcq())
    other = await add_assessment(client, tutor, units[0]["id"], mcq(title="Jingine"))

    partial = ok(await submit(client, learner, quiz, answers=answers(quiz, ["A"], ["D"])), 201)
    assert partial["status"] == "graded"
    assert partial["score_percent"] == 66.67  # 2 of 3 points: Q2 needs exactly {D, E}
    full = ok(await submit(client, learner, quiz, answers=answers(quiz, ["A"], ["D", "E"])), 201)
    assert full["score_percent"] == 100
    assert full["attempt"] == 2
    unanswered = ok(await submit(client, learner, quiz, answers=[]), 201)
    assert unanswered["score_percent"] == 0

    foreign_question = answers(other, ["A"], ["D"])[:1]
    res = await submit(client, learner, quiz, answers=foreign_question)
    assert res.status_code == 422
    assert "answers.0.question_id" in res.json()["error"]["field_errors"]

    foreign_option = [
        {"question_id": quiz["questions"][0]["id"], "option_ids": [option_ids(quiz, 1)["D"]]}
    ]
    res = await submit(client, learner, quiz, answers=foreign_option)
    assert res.status_code == 422
    assert "answers.0.option_ids" in res.json()["error"]["field_errors"]

    two_for_single = answers(quiz, ["A", "B"], [])
    res = await submit(client, learner, quiz, answers=two_for_single)
    assert res.status_code == 422

    # Not entitled: a learner without an enrollment cannot submit.
    res = await submit(client, people["learner2"], quiz, answers=[])
    assert res.status_code == 403


async def test_deadline_attempts_idempotency_and_stale_revision(
    client: AsyncClient,
    people: dict[str, Person],
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    tutor, learner = people["tutor"], people["learner"]
    _version, units = await setup_course(client, people)
    unit_id = units[0]["id"]

    once = await add_assessment(client, tutor, unit_id, mcq(max_attempts=1))
    first = ok(await submit(client, learner, once, key="jaribio-1", answers=[]), 201)
    replay = ok(await submit(client, learner, once, key="jaribio-1", answers=[]), 200)
    assert replay["id"] == first["id"]
    second = await submit(client, learner, once, key="jaribio-2", answers=[])
    assert second.status_code == 409
    assert error_code(second) == ErrorCode.ATTEMPTS_EXHAUSTED
    view = ok(await client.get(f"{API}/assessments/{once['id']}", headers=learner.headers))
    assert view["attempts_remaining"] == 0
    assert view["can_submit"] is False

    # Editing before any submission keeps the revision; after one, it makes a new revision.
    quiz = await add_assessment(client, tutor, unit_id, mcq())
    renamed = ok(
        await client.patch(
            f"{API}/assessments/{quiz['id']}", json={"title": "Jipya"}, headers=tutor.headers
        )
    )
    assert renamed["revision_id"] == quiz["revision_id"]
    ok(await submit(client, learner, quiz, answers=[]), 201)
    revised = ok(
        await client.patch(
            f"{API}/assessments/{quiz['id']}", json={"title": "Toleo 2"}, headers=tutor.headers
        )
    )
    assert revised["revision_id"] != quiz["revision_id"]
    assert revised["revision_number"] == 2
    stale = await submit(client, learner, quiz, revision_id=quiz["revision_id"], answers=[])
    assert stale.status_code == 409
    assert error_code(stale) == ErrorCode.STALE_REVISION
    ok(await submit(client, learner, revised, answers=[]), 201)

    # Deadlines: set in the future, then let it pass.
    timed = await add_assessment(
        client, tutor, unit_id, mcq(deadline=(utc_now() + timedelta(days=1)).isoformat())
    )
    async with session_factory() as session:
        await session.execute(
            update(AssessmentRevision)
            .where(AssessmentRevision.id == uuid.UUID(timed["revision_id"]))
            .values(deadline=utc_now() - timedelta(minutes=1))
        )
        await session.commit()
    late = await submit(client, learner, timed, answers=[])
    assert late.status_code == 409
    assert error_code(late) == ErrorCode.DEADLINE_PASSED


async def test_concurrent_final_attempt_is_rejected(
    client: AsyncClient, people: dict[str, Person], test_settings: Settings
) -> None:
    if test_settings.database_url.startswith("sqlite"):
        # The SQLite test engine shares one connection between sessions, so one request's
        # rollback also discards the other's uncommitted insert. Run with TEST_DATABASE_URL.
        pytest.skip("needs PostgreSQL: concurrent sessions require separate connections")
    tutor, learner = people["tutor"], people["learner"]
    _version, units = await setup_course(client, people)
    once = await add_assessment(client, tutor, units[0]["id"], mcq(max_attempts=1))

    results = await asyncio.gather(
        submit(client, learner, once, key="sambamba-1", answers=[]),
        submit(client, learner, once, key="sambamba-2", answers=[]),
    )
    assert sorted(res.status_code for res in results) == [201, 409], [r.text for r in results]
    mine = ok(await client.get(f"{API}/me/submissions", headers=learner.headers))
    assert mine["total"] == 1


async def test_edit_preserves_original_questions_and_grades(
    client: AsyncClient, people: dict[str, Person]
) -> None:
    tutor, learner = people["tutor"], people["learner"]
    _version, units = await setup_course(client, people)
    quiz = await add_assessment(client, tutor, units[0]["id"], mcq())
    sub = ok(await submit(client, learner, quiz, answers=answers(quiz, ["A"], ["D", "E"])), 201)
    assert sub["score_percent"] == 100
    assert await grade(client, learner) == 100

    changed = mcq()
    changed["questions"][0]["options"] = [{"text": "A"}, {"text": "B", "correct": True}]
    revised = ok(
        await client.patch(
            f"{API}/assessments/{quiz['id']}",
            json={"questions": changed["questions"]},
            headers=tutor.headers,
        )
    )
    assert revised["revision_number"] == 2
    assert revised["questions"][0]["id"] != quiz["questions"][0]["id"]

    detail = ok(await client.get(f"{API}/submissions/{sub['id']}", headers=tutor.headers))
    assert detail["submission"]["score_percent"] == 100
    assert detail["assessment"]["revision_id"] == quiz["revision_id"]
    assert detail["assessment"]["questions"] == quiz["questions"]
    assert await grade(client, learner) == 100


# ---------------------------------------------------------------------- BE-07


async def test_practical_review_draft_publish_and_notifications(
    client: AsyncClient, people: dict[str, Person]
) -> None:
    tutor, learner = people["tutor"], people["learner"]
    _version, units = await setup_course(client, people)
    task = await add_assessment(client, tutor, units[0]["id"], practical(notify_tutor=True))

    file = ok(await upload(client, learner, "submission", PDF_BYTES, "bajeti.pdf"), 201)
    empty = await submit(client, learner, task)
    assert empty.status_code == 422
    bad_link = await submit(client, learner, task, links=["http://example.com/kazi"])
    assert bad_link.status_code == 422
    sub = ok(
        await submit(
            client, learner, task, file_ids=[file["id"]], links=["https://example.com/kazi"]
        ),
        201,
    )
    assert sub["status"] == "awaiting_review"
    assert [n["type"] for n in await notifications(client, tutor)] == ["submission_received"]

    queue = ok(await client.get(f"{API}/review-queue", headers=tutor.headers))
    assert [item["id"] for item in queue["items"]] == [sub["id"]]
    assert (
        ok(await client.get(f"{API}/review-queue", headers=people["tutor2"].headers))["total"] == 0
    )

    review_url = f"{API}/submissions/{sub['id']}/review"
    out_of_range = await client.patch(
        review_url, json={"action": "publish", "score_percent": 150}, headers=tutor.headers
    )
    assert out_of_range.status_code == 422
    stranger = await client.patch(
        review_url, json={"action": "draft", "score_percent": 50}, headers=people["tutor2"].headers
    )
    assert stranger.status_code == 403

    draft = {"action": "draft", "score_percent": 80, "feedback": "Rasimu"}
    ok(await client.patch(review_url, json=draft, headers=tutor.headers))
    learner_detail = ok(await client.get(f"{API}/submissions/{sub['id']}", headers=learner.headers))
    assert learner_detail["submission"]["score_percent"] is None
    assert learner_detail["submission"]["feedback"] is None
    assert learner_detail["review"] is None
    assert "Rasimu" not in json.dumps(learner_detail)
    staff_detail = ok(await client.get(f"{API}/submissions/{sub['id']}", headers=tutor.headers))
    assert staff_detail["review"]["state"] == "draft"
    assert await notifications(client, learner) == []

    published = {"action": "publish", "score_percent": 85, "feedback": "Kazi nzuri"}
    ok(await client.patch(review_url, json=published, headers=tutor.headers))
    republished = {**published, "score_percent": 90}
    final = ok(await client.patch(review_url, json=republished, headers=tutor.headers))
    assert final["status"] == "graded"
    assert final["score_percent"] == 90
    learner_notices = await notifications(client, learner)
    assert [n["type"] for n in learner_notices] == ["feedback_published"]
    assert learner_notices[0]["target_path"] == f"/submissions/{sub['id']}"

    # Submission files: the owner and course staff can open them; other learners cannot.
    for person, expected in (
        (learner, 200),
        (tutor, 200),
        (people["tutor2"], 404),
        (people["learner2"], 404),
    ):
        res = await client.get(f"{API}/files/{file['id']}", headers=person.headers)
        assert res.status_code == expected, (person, res.text)
    other_detail = await client.get(
        f"{API}/submissions/{sub['id']}", headers=people["learner2"].headers
    )
    assert other_detail.status_code == 404


async def test_revision_request_gives_the_attempt_back(
    client: AsyncClient, people: dict[str, Person]
) -> None:
    tutor, learner = people["tutor"], people["learner"]
    _version, units = await setup_course(client, people)
    task = await add_assessment(client, tutor, units[0]["id"], practical(max_attempts=1))
    sub = ok(await submit(client, learner, task, links=["https://example.com/v1"]), 201)

    review_url = f"{API}/submissions/{sub['id']}/review"
    no_feedback = await client.patch(
        review_url, json={"action": "request_revision"}, headers=tutor.headers
    )
    assert no_feedback.status_code == 422
    returned = ok(
        await client.patch(
            review_url,
            json={"action": "request_revision", "feedback": "Ongeza jedwali"},
            headers=tutor.headers,
        )
    )
    assert returned["status"] == "revision_requested"
    assert [n["type"] for n in await notifications(client, learner)] == ["revision_requested"]

    view = ok(await client.get(f"{API}/assessments/{task['id']}", headers=learner.headers))
    assert view["attempts_remaining"] == 1
    second = ok(await submit(client, learner, task, links=["https://example.com/v2"]), 201)
    assert second["attempt"] == 2


# ---------------------------------------------------------- grades and progress


async def test_gradebook_best_attempt_mean_and_pending(
    client: AsyncClient, people: dict[str, Person]
) -> None:
    tutor, learner = people["tutor"], people["learner"]
    _version, units = await setup_course(client, people)
    quiz = await add_assessment(client, tutor, units[0]["id"], mcq())
    task = await add_assessment(client, tutor, units[0]["id"], practical())
    await add_assessment(
        client, tutor, units[0]["id"], {"type": "practical", "title": "Haina alama"}
    )
    assert await grade(client, learner) is None

    ok(await submit(client, learner, quiz, answers=answers(quiz, ["A"], [])), 201)  # 66.67
    ok(await submit(client, learner, quiz, answers=[]), 201)  # 0: never lowers the grade (D1)
    assert await grade(client, learner) == 66.67

    sub = ok(await submit(client, learner, task, links=["https://example.com/kazi"]), 201)
    grades = ok(await client.get(f"{API}/me/grades", headers=learner.headers))["items"][0]
    assert grades["grade_percent"] == 66.67
    assert grades["pending_count"] == 1
    by_title = {item["title"]: item for item in grades["assessments"]}
    assert set(by_title) == {"Jaribio la Excel", "Tengeneza bajeti"}  # ungraded excluded
    assert by_title["Tengeneza bajeti"]["pending"] is True
    assert by_title["Tengeneza bajeti"]["score_percent"] is None

    ok(
        await client.patch(
            f"{API}/submissions/{sub['id']}/review",
            json={"action": "publish", "score_percent": 100},
            headers=tutor.headers,
        )
    )
    assert await grade(client, learner) == 83.34  # (66.67 + 100) / 2, rounded

    portfolio = ok(await client.get(f"{API}/me/portfolio", headers=learner.headers))
    assert [item["id"] for item in portfolio["items"]] == [sub["id"]]


async def test_pass_to_progress_until_attempts_run_out(
    client: AsyncClient, people: dict[str, Person]
) -> None:
    tutor, learner = people["tutor"], people["learner"]
    _version, units = await setup_course(client, people, [("Somo 1", True), ("Somo 2", True)])
    first, second = units
    quiz = await add_assessment(client, tutor, first["id"], mcq(pass_mark=60, max_attempts=2))
    await add_assessment(
        client, tutor, first["id"], {"type": "practical", "title": "Hiari", "required": False}
    )
    exercise = await add_assessment(
        client, tutor, second["id"], {"type": "exercise", "title": "Zoezi"}
    )

    complete_first = f"{API}/units/{first['id']}/complete"
    ok(await submit(client, learner, quiz, answers=[]), 201)  # 0%: failed, 1 attempt left
    blocked = await client.post(complete_first, headers=learner.headers)
    assert blocked.status_code == 409
    assert error_code(blocked) == ErrorCode.ASSESSMENTS_INCOMPLETE
    locked = await client.get(f"{API}/assessments/{exercise['id']}", headers=learner.headers)
    assert locked.status_code == 403  # unit 2 still locked

    ok(await submit(client, learner, quiz, answers=[]), 201)  # failed again; no attempts left
    view = ok(await client.get(f"{API}/assessments/{quiz['id']}", headers=learner.headers))
    assert view["passed"] is False
    assert view["requirement_met"] is True
    ok(await client.post(complete_first, headers=learner.headers))  # optional work never blocks

    complete_second = f"{API}/units/{second['id']}/complete"
    blocked = await client.post(complete_second, headers=learner.headers)
    assert error_code(blocked) == ErrorCode.ASSESSMENTS_INCOMPLETE
    not_exercise = await client.post(
        f"{API}/assessments/{quiz['id']}/complete", headers=learner.headers
    )
    assert not_exercise.status_code == 400
    done = ok(
        await client.post(f"{API}/assessments/{exercise['id']}/complete", headers=learner.headers)
    )
    assert done["submission"]["status"] == "submitted"
    again = ok(
        await client.post(f"{API}/assessments/{exercise['id']}/complete", headers=learner.headers)
    )
    assert again["submission"]["id"] == done["submission"]["id"]
    enrollment = ok(await client.post(complete_second, headers=learner.headers))
    assert enrollment["status"] == "completed"


# ---------------------------------------------------------------------- BE-11


async def test_targeted_support_only_reaches_the_roster(
    client: AsyncClient, people: dict[str, Person]
) -> None:
    tutor, learner = people["tutor"], people["learner"]
    version, _units = await setup_course(client, people)
    body = {"version_id": version["id"], "title": "Msaada", "message": "Tuonane Jumanne."}

    outsider = await client.post(
        f"{API}/notifications/targeted",
        json={**body, "learner_ids": [str(learner.id), str(people["learner2"].id)]},
        headers=tutor.headers,
    )
    assert outsider.status_code == 422
    stranger = await client.post(
        f"{API}/notifications/targeted",
        json={**body, "learner_ids": [str(learner.id)]},
        headers=people["tutor2"].headers,
    )
    assert stranger.status_code == 403
    sent = ok(
        await client.post(
            f"{API}/notifications/targeted",
            json={**body, "learner_ids": [str(learner.id)]},
            headers=tutor.headers,
        )
    )
    assert sent == {"sent_count": 1}

    notice = (await notifications(client, learner))[0]
    assert notice["type"] == "targeted_support"
    foreign = await client.patch(
        f"{API}/notifications/{notice['id']}",
        json={"read": True},
        headers=people["learner2"].headers,
    )
    assert foreign.status_code == 404
    read = ok(
        await client.patch(
            f"{API}/notifications/{notice['id']}", json={"read": True}, headers=learner.headers
        )
    )
    assert read["read_at"] is not None
    unread = ok(await client.get(f"{API}/notifications?unread_only=true", headers=learner.headers))
    assert unread["total"] == 0


async def test_new_edition_notifies_learners_of_earlier_editions(
    client: AsyncClient, people: dict[str, Person]
) -> None:
    tutor, learner = people["tutor"], people["learner"]
    version, _units = await setup_course(client, people)
    v2 = ok(
        await client.post(f"{API}/courses/{version['course_id']}/versions", headers=tutor.headers),
        201,
    )
    ok(
        await client.patch(
            f"{API}/versions/{v2['id']}", json={"title": "Toleo 2"}, headers=tutor.headers
        )
    )
    unit = await add_unit(client, tutor, v2["id"], "Somo jipya")
    await add_text_resource(client, tutor, unit["id"])
    ok(await client.post(f"{API}/versions/{v2['id']}/publish", headers=tutor.headers))

    notices = await notifications(client, learner)
    assert [n["type"] for n in notices] == ["new_version"]
    assert notices[0]["target_path"] == f"/versions/{v2['id']}"
    assert await notifications(client, people["learner2"]) == []


async def test_unit_with_submissions_cannot_be_deleted(
    client: AsyncClient, people: dict[str, Person]
) -> None:
    tutor, learner = people["tutor"], people["learner"]
    version = await create_course(client, tutor)
    unit = await add_unit(client, tutor, version["id"], "Somo")
    await add_text_resource(client, tutor, unit["id"])
    quiz = await add_assessment(client, tutor, unit["id"], mcq())
    ok(await client.post(f"{API}/versions/{version['id']}/publish", headers=tutor.headers))
    await enroll(client, learner, version["id"])
    ok(await submit(client, learner, quiz, answers=[]), 201)

    res = await client.delete(f"{API}/units/{unit['id']}", headers=tutor.headers)
    assert res.status_code == 409
    res = await client.delete(f"{API}/assessments/{quiz['id']}", headers=tutor.headers)
    assert res.status_code == 409
