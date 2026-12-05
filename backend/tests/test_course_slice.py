"""Slice 2 (Course) acceptance tests: BE-02 courses/versions, BE-03 content, BE-04 files,
BE-08 free enrolment, sequential locks and completion. Synthetic data only."""

from __future__ import annotations

import uuid
from datetime import timedelta
from pathlib import Path
from typing import Any

from httpx import AsyncClient, Response

from app.core.config import Settings
from app.core.errors import ErrorCode
from app.database.base import utc_now
from app.integrations.storage.local import LocalDiskStorage
from tests.conftest import Person

API = "/api/v1"
PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
PDF_BYTES = b"%PDF-1.7\n% synthetic test document\n" + b"0" * 64


def ok(res: Response, expected: int = 200) -> Any:
    assert res.status_code == expected, res.text
    return res.json() if res.content else None


def error_code(res: Response) -> str:
    return res.json()["error"]["code"]


async def create_course(client: AsyncClient, staff: Person, **fields: Any) -> dict[str, Any]:
    payload = {"title": "Excel kwa Biashara", **fields}
    return ok(await client.post(f"{API}/courses", json=payload, headers=staff.headers), 201)


async def add_unit(
    client: AsyncClient, staff: Person, version_id: str, title: str, *, required: bool = True
) -> dict[str, Any]:
    return ok(
        await client.post(
            f"{API}/versions/{version_id}/units",
            json={"title": title, "required": required},
            headers=staff.headers,
        ),
        201,
    )


async def add_text_resource(client: AsyncClient, staff: Person, unit_id: str) -> dict[str, Any]:
    return ok(
        await client.post(
            f"{API}/units/{unit_id}/resources",
            json={"type": "text", "title": "Somo", "text": "Maelezo ya somo."},
            headers=staff.headers,
        ),
        201,
    )


async def published_course(
    client: AsyncClient,
    staff: Person,
    units: list[tuple[str, bool]],
    **fields: Any,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    version = await create_course(client, staff, **fields)
    created = []
    for title, required in units:
        unit = await add_unit(client, staff, version["id"], title, required=required)
        await add_text_resource(client, staff, unit["id"])
        created.append(unit)
    published = ok(
        await client.post(f"{API}/versions/{version['id']}/publish", headers=staff.headers)
    )
    return published, created


async def upload(
    client: AsyncClient, person: Person, purpose: str, data: bytes, filename: str
) -> Response:
    return await client.post(
        f"{API}/files",
        data={"purpose": purpose},
        files={"file": (filename, data, "application/octet-stream")},
        headers=person.headers,
    )


# ---------------------------------------------------------------------- BE-02


async def test_course_creation_roles_and_tutor_scope(
    client: AsyncClient, people: dict[str, Person]
) -> None:
    learner_attempt = await client.post(
        f"{API}/courses", json={"title": "X"}, headers=people["learner"].headers
    )
    assert learner_attempt.status_code == 403

    version = await create_course(client, people["tutor"], tags=["Excel", "excel", " Biashara "])
    assert version["status"] == "draft"
    assert version["version_number"] == 1
    assert version["tags"] == ["excel", "biashara"]

    # The creating tutor is assigned automatically; another tutor is not.
    mine = ok(await client.get(f"{API}/staff/courses", headers=people["tutor"].headers))
    assert [item["id"] for item in mine["items"]] == [version["id"]]
    theirs = ok(await client.get(f"{API}/staff/courses", headers=people["tutor2"].headers))
    assert theirs["total"] == 0

    patch = {"description": "Jifunze Excel"}
    denied = await client.patch(
        f"{API}/versions/{version['id']}", json=patch, headers=people["tutor2"].headers
    )
    assert denied.status_code == 403

    # Only active tutors can be assigned, and only by the super admin.
    tutors_url = f"{API}/courses/{version['course_id']}/tutors"
    by_tutor = await client.put(
        tutors_url, json={"tutor_ids": [str(people["tutor2"].id)]}, headers=people["tutor"].headers
    )
    assert by_tutor.status_code == 403
    bad = await client.put(
        tutors_url,
        json={"tutor_ids": [str(people["learner"].id)]},
        headers=people["admin"].headers,
    )
    assert bad.status_code == 422
    assigned = ok(
        await client.put(
            tutors_url,
            json={"tutor_ids": [str(people["tutor2"].id)]},
            headers=people["admin"].headers,
        )
    )
    assert [user["id"] for user in assigned] == [str(people["tutor2"].id)]
    ok(
        await client.patch(
            f"{API}/versions/{version['id']}", json=patch, headers=people["tutor2"].headers
        )
    )
    replaced = await client.patch(
        f"{API}/versions/{version['id']}", json=patch, headers=people["tutor"].headers
    )
    assert replaced.status_code == 403

    # Drafts are invisible to learners (404, not 403).
    hidden = await client.get(f"{API}/versions/{version['id']}", headers=people["learner"].headers)
    assert hidden.status_code == 404


async def test_publish_validation_standalone_and_price_rules(
    client: AsyncClient, people: dict[str, Person]
) -> None:
    tutor = people["tutor"]
    cheap = await client.post(
        f"{API}/courses",
        json={"title": "Paid", "access_type": "paid", "price_tzs": 100},
        headers=tutor.headers,
    )
    assert cheap.status_code == 422
    assert "price_tzs" in cheap.json()["error"]["field_errors"]

    version = await create_course(client, tutor, structure="standalone")
    publish_url = f"{API}/versions/{version['id']}/publish"
    no_units = await client.post(publish_url, headers=tutor.headers)
    assert no_units.status_code == 422
    assert error_code(no_units) == ErrorCode.PUBLISH_VALIDATION_FAILED
    assert "units" in no_units.json()["error"]["field_errors"]

    unit = await add_unit(client, tutor, version["id"], "Somo pekee")
    second = await client.post(
        f"{API}/versions/{version['id']}/units", json={"title": "Two"}, headers=tutor.headers
    )
    assert second.status_code == 400

    no_resources = await client.post(publish_url, headers=tutor.headers)
    assert no_resources.status_code == 422
    assert "resources" in no_resources.json()["error"]["field_errors"]

    await add_text_resource(client, tutor, unit["id"])
    published = ok(await client.post(publish_url, headers=tutor.headers))
    assert published["status"] == "published"
    assert published["published_at"] is not None
    again = await client.post(publish_url, headers=tutor.headers)
    assert again.status_code == 409

    modular = await create_course(client, tutor)
    await add_unit(client, tutor, modular["id"], "One")
    duplicate = await client.post(
        f"{API}/versions/{modular['id']}/units",
        json={"title": "Clash", "position": 1},
        headers=tutor.headers,
    )
    assert duplicate.status_code == 409


async def test_new_version_is_blank_and_catalogue_shows_latest_published(
    client: AsyncClient, people: dict[str, Person]
) -> None:
    tutor, learner, learner2 = people["tutor"], people["learner"], people["learner2"]
    v1, _units = await published_course(
        client, tutor, [("Utangulizi", True)], tags=["excel"], description="Toleo la kwanza"
    )
    ok(await client.post(f"{API}/versions/{v1['id']}/enroll", headers=learner.headers), 201)

    v2 = ok(
        await client.post(f"{API}/courses/{v1['course_id']}/versions", headers=tutor.headers), 201
    )
    assert v2["version_number"] == 2
    assert v2["status"] == "draft"
    # Blank: nothing is copied from v1.
    assert v2["title"] is None
    assert v2["description"] is None
    assert v2["tags"] == []
    assert v2["price_tzs"] == 0
    assert ok(await client.get(f"{API}/versions/{v2['id']}/units", headers=tutor.headers)) == []

    catalogue = ok(await client.get(f"{API}/courses"))
    assert [item["id"] for item in catalogue["items"]] == [v1["id"]]
    assert [
        {"position": u["position"], "title": u["title"]}
        for u in catalogue["items"][0]["public_outline"]
    ] == [{"position": 1, "title": "Utangulizi"}]
    by_tag = ok(await client.get(f"{API}/courses", params={"tag": "EXCEL"}))
    assert by_tag["total"] == 1
    assert ok(await client.get(f"{API}/courses", params={"tag": "word"}))["total"] == 0

    ok(
        await client.patch(
            f"{API}/versions/{v2['id']}",
            json={"title": "Excel v2", "access_type": "paid", "price_tzs": 5000},
            headers=tutor.headers,
        )
    )
    unit = await add_unit(client, tutor, v2["id"], "Mpya")
    await add_text_resource(client, tutor, unit["id"])
    ok(await client.post(f"{API}/versions/{v2['id']}/publish", headers=tutor.headers))

    catalogue = ok(await client.get(f"{API}/courses", headers=learner.headers))
    assert [item["id"] for item in catalogue["items"]] == [v2["id"]]
    assert catalogue["items"][0]["owned"] is False  # separate purchase per version
    old = ok(await client.get(f"{API}/versions/{v1['id']}", headers=learner.headers))
    assert old["owned"] is True

    # Archiving removes v1 from discovery but not from its learners.
    ok(await client.post(f"{API}/versions/{v1['id']}/archive", headers=tutor.headers))
    assert (
        await client.post(f"{API}/versions/{v1['id']}/archive", headers=tutor.headers)
    ).status_code == 409
    ok(await client.get(f"{API}/versions/{v1['id']}", headers=learner.headers))
    ok(await client.get(f"{API}/versions/{v1['id']}/units", headers=learner.headers))
    stranger = await client.get(f"{API}/versions/{v1['id']}", headers=learner2.headers)
    assert stranger.status_code == 404
    versions = ok(
        await client.get(f"{API}/courses/{v1['course_id']}/versions", headers=learner2.headers)
    )
    assert [item["id"] for item in versions["items"]] == [v2["id"]]


# ---------------------------------------------------------------------- BE-03


async def test_resource_type_rules(client: AsyncClient, people: dict[str, Person]) -> None:
    tutor = people["tutor"]
    version = await create_course(client, tutor)
    unit = await add_unit(client, tutor, version["id"], "Video")
    url = f"{API}/units/{unit['id']}/resources"

    async def post(body: dict[str, Any]) -> Response:
        return await client.post(url, json={"title": "R", **body}, headers=tutor.headers)

    assert (await post({"type": "audio"})).status_code == 422
    raw_video_type = await post({"type": "video_upload", "file_id": str(uuid.uuid4())})
    assert raw_video_type.status_code == 422
    assert "type" in raw_video_type.json()["error"]["field_errors"]
    not_https = await post({"type": "youtube", "url": "http://youtube.com/watch?v=abc"})
    assert not_https.status_code == 422
    wrong_host = await post({"type": "youtube", "url": "https://vimeo.com/123"})
    assert "url" in wrong_host.json()["error"]["field_errors"]
    assert (await post({"type": "text"})).status_code == 422
    assert (await post({"type": "pdf"})).status_code == 422
    mixed = await post({"type": "text", "text": "Hi", "url": "https://youtu.be/abc"})
    assert mixed.status_code == 422

    thumbnail = ok(await upload(client, tutor, "thumbnail", PNG_BYTES, "cover.png"), 201)
    wrong_purpose = await post({"type": "pdf", "file_id": thumbnail["id"]})
    assert wrong_purpose.status_code == 422

    video = ok(
        await post(
            {"type": "youtube", "url": "https://youtu.be/abc123", "transcript": "Maandishi"}
        ),
        201,
    )
    assert video["transcript"] == "Maandishi"
    ok(
        await client.patch(
            f"{API}/resources/{video['id']}",
            json={"url": "https://www.youtube-nocookie.com/embed/xyz"},
            headers=tutor.headers,
        )
    )
    bad_patch = await client.patch(
        f"{API}/resources/{video['id']}",
        json={"url": "https://evil.example/x"},
        headers=tutor.headers,
    )
    assert bad_patch.status_code == 422


async def test_unit_reorder_and_delete_protection(
    client: AsyncClient, people: dict[str, Person]
) -> None:
    tutor, learner = people["tutor"], people["learner"]
    version, units = await published_course(client, tutor, [("A", True), ("B", True), ("C", True)])
    ok(
        await client.patch(
            f"{API}/units/{units[2]['id']}", json={"position": 1}, headers=tutor.headers
        )
    )
    order = ok(await client.get(f"{API}/versions/{version['id']}/units", headers=tutor.headers))
    assert [unit["title"] for unit in order] == ["C", "A", "B"]
    ok(
        await client.patch(
            f"{API}/units/{units[2]['id']}", json={"position": 3}, headers=tutor.headers
        )
    )
    order = ok(await client.get(f"{API}/versions/{version['id']}/units", headers=tutor.headers))
    assert [unit["title"] for unit in order] == ["A", "B", "C"]
    assert [unit["position"] for unit in order] == [1, 2, 3]

    ok(await client.post(f"{API}/versions/{version['id']}/enroll", headers=learner.headers), 201)
    ok(await client.post(f"{API}/units/{units[0]['id']}/complete", headers=learner.headers))
    protected = await client.delete(f"{API}/units/{units[0]['id']}", headers=tutor.headers)
    assert protected.status_code == 409
    removable = await client.delete(f"{API}/units/{units[2]['id']}", headers=tutor.headers)
    assert removable.status_code == 204


async def test_tools_lifecycle(client: AsyncClient, people: dict[str, Person]) -> None:
    tutor, learner = people["tutor"], people["learner"]
    insecure = await client.post(
        f"{API}/tools", json={"name": "Canva", "url": "http://canva.com"}, headers=tutor.headers
    )
    assert insecure.status_code == 422
    by_learner = await client.post(
        f"{API}/tools", json={"name": "Canva", "url": "https://canva.com"}, headers=learner.headers
    )
    assert by_learner.status_code == 403
    tool = ok(
        await client.post(
            f"{API}/tools",
            json={"name": "Canva", "url": "https://www.canva.com"},
            headers=tutor.headers,
        ),
        201,
    )

    version, units = await published_course(client, tutor, [("Muundo", True)])
    attached = ok(
        await client.put(
            f"{API}/units/{units[0]['id']}/tools",
            json={"tool_ids": [tool["id"], tool["id"]]},
            headers=tutor.headers,
        )
    )
    assert [item["id"] for item in attached] == [tool["id"]]

    not_enrolled = await client.get(f"{API}/units/{units[0]['id']}/tools", headers=learner.headers)
    assert not_enrolled.status_code == 403
    ok(await client.post(f"{API}/versions/{version['id']}/enroll", headers=learner.headers), 201)
    visible = ok(await client.get(f"{API}/units/{units[0]['id']}/tools", headers=learner.headers))
    assert [item["name"] for item in visible] == ["Canva"]

    in_use = await client.delete(f"{API}/tools/{tool['id']}", headers=tutor.headers)
    assert in_use.status_code == 409


# ---------------------------------------------------------------------- BE-04


async def test_file_upload_validation_and_signed_access(
    client: AsyncClient,
    people: dict[str, Person],
    test_settings: Settings,
) -> None:
    tutor, learner, learner2 = people["tutor"], people["learner"], people["learner2"]

    wrong_role = await upload(client, learner, "resource", PDF_BYTES, "notes.pdf")
    assert wrong_role.status_code == 403

    # The declared name/extension is ignored: PNG bytes are not a PDF resource... but they
    # are also not an allowed resource type at all, so they are rejected.
    disguised = await upload(client, tutor, "resource", PNG_BYTES, "notes.pdf")
    assert disguised.status_code == 422
    assert error_code(disguised) == ErrorCode.UNSUPPORTED_FILE_TYPE
    mp4_bytes = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 64
    raw_mp4 = await upload(client, tutor, "resource", mp4_bytes, "lesson.mp4")
    assert raw_mp4.status_code == 422
    assert error_code(raw_mp4) == ErrorCode.UNSUPPORTED_FILE_TYPE
    text_file = await upload(client, tutor, "thumbnail", b"just text, not an image", "x.png")
    assert error_code(text_file) == ErrorCode.UNSUPPORTED_FILE_TYPE

    original_limit = test_settings.max_resource_bytes
    test_settings.max_resource_bytes = 16
    try:
        too_big = await upload(client, tutor, "resource", PDF_BYTES, "big.pdf")
    finally:
        test_settings.max_resource_bytes = original_limit
    assert too_big.status_code == 422
    assert error_code(too_big) == ErrorCode.FILE_TOO_LARGE

    pdf = ok(await upload(client, tutor, "resource", PDF_BYTES, "../../somo la kwanza.pdf"), 201)
    assert pdf["status"] == "ready"
    assert pdf["mime_type"] == "application/pdf"
    assert pdf["name"] == "somo la kwanza.pdf"  # path parts stripped

    version = await create_course(client, tutor)
    unit = await add_unit(client, tutor, version["id"], "PDF")
    ok(
        await client.post(
            f"{API}/units/{unit['id']}/resources",
            json={"type": "pdf", "title": "Kitabu", "file_id": pdf["id"]},
            headers=tutor.headers,
        ),
        201,
    )
    ok(await client.post(f"{API}/versions/{version['id']}/publish", headers=tutor.headers))

    # Another learner, not enrolled, cannot see the file or get a link (404: no probing).
    assert (
        await client.get(f"{API}/files/{pdf['id']}", headers=learner2.headers)
    ).status_code == 404
    assert (
        await client.get(f"{API}/files/{pdf['id']}/access", headers=learner2.headers)
    ).status_code == 404

    ok(await client.post(f"{API}/versions/{version['id']}/enroll", headers=learner.headers), 201)
    access = ok(await client.get(f"{API}/files/{pdf['id']}/access", headers=learner.headers))
    content = await client.get(access["url"])
    assert content.status_code == 200
    assert content.content == PDF_BYTES
    assert content.headers["content-type"] == "application/pdf"
    assert content.headers["x-content-type-options"] == "nosniff"

    tampered = await client.get(access["url"][:-4] + "0000")
    assert tampered.status_code == 403

    storage = LocalDiskStorage(
        root=Path(test_settings.local_storage_dir),
        secret_key=test_settings.secret_key,
        base_url=test_settings.public_api_base_url,
        api_prefix=test_settings.api_v1_prefix,
    )
    expired_url = storage.signed_url(
        file_id=uuid.UUID(pdf["id"]), expires_at=utc_now() - timedelta(seconds=5)
    )
    assert (await client.get(expired_url)).status_code == 403


# ---------------------------------------------------------------------- BE-08


async def test_free_enrolment_sequential_locks_and_completion(
    client: AsyncClient, people: dict[str, Person]
) -> None:
    tutor, learner = people["tutor"], people["learner"]
    version, units = await published_course(
        client, tutor, [("Kwanza", True), ("Ziada", False), ("Tatu", True)]
    )
    u1, u2, u3 = (unit["id"] for unit in units)

    not_enrolled = await client.get(
        f"{API}/versions/{version['id']}/units", headers=learner.headers
    )
    assert not_enrolled.status_code == 403

    enroll_url = f"{API}/versions/{version['id']}/enroll"
    first = ok(await client.post(enroll_url, headers=learner.headers), 201)
    again = ok(await client.post(enroll_url, headers=learner.headers), 200)
    assert first["id"] == again["id"]
    assert first["progress_percent"] == 0.0
    assert first["grade_percent"] is None

    states = ok(await client.get(f"{API}/versions/{version['id']}/units", headers=learner.headers))
    assert [(unit["locked"], unit["completed"]) for unit in states] == [
        (False, False),
        (True, False),
        (True, False),
    ]

    locked = await client.get(f"{API}/units/{u3}/resources", headers=learner.headers)
    assert locked.status_code == 403
    assert error_code(locked) == ErrorCode.UNIT_LOCKED
    locked_complete = await client.post(f"{API}/units/{u3}/complete", headers=learner.headers)
    assert error_code(locked_complete) == ErrorCode.UNIT_LOCKED

    after_first = ok(await client.post(f"{API}/units/{u1}/complete", headers=learner.headers))
    assert after_first["status"] == "active"
    assert after_first["progress_percent"] == 50.0  # 1 of 2 required units

    # The optional unit never blocks: unit 3 is open without completing unit 2.
    ok(await client.get(f"{API}/units/{u3}/resources", headers=learner.headers))
    ok(await client.get(f"{API}/units/{u2}/resources", headers=learner.headers))
    done = ok(await client.post(f"{API}/units/{u3}/complete", headers=learner.headers))
    assert done["status"] == "completed"
    assert done["progress_percent"] == 100.0
    assert done["completed_at"] is not None

    mine = ok(await client.get(f"{API}/me/enrollments", headers=learner.headers))
    assert mine["total"] == 1
    assert mine["items"][0]["status"] == "completed"


async def test_paid_and_unpublished_versions_cannot_be_enrolled_for_free(
    client: AsyncClient, people: dict[str, Person]
) -> None:
    tutor, learner = people["tutor"], people["learner"]
    paid, _ = await published_course(
        client, tutor, [("Somo", True)], access_type="paid", price_tzs=5000
    )
    payment = await client.post(f"{API}/versions/{paid['id']}/enroll", headers=learner.headers)
    assert payment.status_code == 400
    assert error_code(payment) == ErrorCode.PAYMENT_REQUIRED

    draft = await create_course(client, tutor)
    hidden = await client.post(f"{API}/versions/{draft['id']}/enroll", headers=learner.headers)
    assert hidden.status_code == 404

    staff_enrol = await client.post(f"{API}/versions/{paid['id']}/enroll", headers=tutor.headers)
    assert staff_enrol.status_code == 403


async def test_course_without_youtube_publishes_with_pdf_text_and_assessment_only_units(
    client: AsyncClient, people: dict[str, Person]
) -> None:
    tutor, learner = people["tutor"], people["learner"]
    pdf = ok(await upload(client, tutor, "resource", PDF_BYTES, "mwongozo.pdf"), 201)

    version = await create_course(client, tutor, title="Uhasibu Bila Video")
    u_text = await add_unit(client, tutor, version["id"], "Somo la Maandishi")
    u_pdf = await add_unit(client, tutor, version["id"], "Mwongozo wa PDF")
    u_quiz = await add_unit(client, tutor, version["id"], "Jaribio la Mwisho")

    await add_text_resource(client, tutor, u_text["id"])
    ok(
        await client.post(
            f"{API}/units/{u_pdf['id']}/resources",
            json={"type": "pdf", "title": "Mwongozo", "file_id": pdf["id"]},
            headers=tutor.headers,
        ),
        201,
    )
    quiz = ok(
        await client.post(
            f"{API}/units/{u_quiz['id']}/assessments",
            json={
                "title": "Maswali",
                "type": "mcq",
                "required": True,
                "graded": True,
                "questions": [
                    {
                        "text": "1 + 1 = ?",
                        "points": 10,
                        "options": [
                            {"text": "2", "correct": True},
                            {"text": "3", "correct": False},
                        ],
                    }
                ],
            },
            headers=tutor.headers,
        ),
        201,
    )

    published = ok(
        await client.post(f"{API}/versions/{version['id']}/publish", headers=tutor.headers)
    )
    assert published["status"] == "published"

    ok(await client.post(f"{API}/versions/{version['id']}/enroll", headers=learner.headers), 201)
    ok(await client.post(f"{API}/units/{u_text['id']}/complete", headers=learner.headers))
    ok(await client.post(f"{API}/units/{u_pdf['id']}/complete", headers=learner.headers))

    learner_quiz = ok(await client.get(f"{API}/assessments/{quiz['id']}", headers=learner.headers))
    q = learner_quiz["questions"][0]
    correct_opt = next(opt["id"] for opt in q["options"] if opt["text"] == "2")
    ok(
        await client.post(
            f"{API}/assessments/{quiz['id']}/submissions",
            headers={**learner.headers, "Idempotency-Key": "no-youtube-quiz-1"},
            json={
                "revision_id": learner_quiz["revision_id"],
                "answers": [{"question_id": q["id"], "option_ids": [correct_opt]}],
            },
        ),
        201,
    )
    done = ok(await client.post(f"{API}/units/{u_quiz['id']}/complete", headers=learner.headers))
    assert done["status"] == "completed"
    assert done["progress_percent"] == 100.0
