"""Acceptance & security tests for Admin Team Management (`Timu ya Kua Kidijitali`)."""

from __future__ import annotations

from httpx import AsyncClient

from tests.conftest import Person
from tests.test_course_slice import API, PNG_BYTES, ok, upload


async def test_team_management_admin_crud_and_public_listing(
    client: AsyncClient, people: dict[str, Person]
) -> None:
    admin, tutor, learner = people["admin"], people["tutor"], people["learner"]

    # Non-admins cannot access admin team endpoints.
    for non_admin in (tutor, learner):
        assert (await client.get(f"{API}/admin/team", headers=non_admin.headers)).status_code == 403
        assert (
            await client.post(
                f"{API}/admin/team",
                json={"name": "Blocked User", "title": "Member"},
                headers=non_admin.headers,
            )
        ).status_code == 403

    # Admin uploads a photo and creates two team members (one active, one inactive).
    photo = ok(await upload(client, admin, "thumbnail", PNG_BYTES, "avatar.png"), 201)
    first = ok(
        await client.post(
            f"{API}/admin/team",
            json={
                "name": "Casto Malimali",
                "title": "Backend Engineer",
                "bio": "Mbunifu wa mifumo ya Kua Kidijitali.",
                "photo_file_id": photo["id"],
                "user_id": str(admin.id),
                "position": 1,
                "active": True,
            },
            headers=admin.headers,
        ),
        201,
    )
    assert first["photo_url"] is not None
    assert first["user_id"] == str(admin.id)

    hidden = ok(
        await client.post(
            f"{API}/admin/team",
            json={"name": "Hidden Member", "title": "Advisor", "position": 2, "active": False},
            headers=admin.headers,
        ),
        201,
    )

    # Linking the same user_id twice fails with 409.
    dup_user = await client.post(
        f"{API}/admin/team",
        json={"name": "Duplicate Link", "title": "Member", "user_id": str(admin.id)},
        headers=admin.headers,
    )
    assert dup_user.status_code == 409

    # Public GET /team shows only active members ordered by position (no auth required).
    public = ok(await client.get(f"{API}/team"))
    assert [m["name"] for m in public] == ["Casto Malimali"]

    # Admin GET /admin/team sees all members and supports search & active filters.
    all_admin = ok(await client.get(f"{API}/admin/team", headers=admin.headers))
    assert all_admin["total"] == 2
    filtered = ok(
        await client.get(f"{API}/admin/team", params={"search": "casto"}, headers=admin.headers)
    )
    assert [m["id"] for m in filtered["items"]] == [first["id"]]

    # Admin updates and deletes a member.
    updated = ok(
        await client.patch(
            f"{API}/admin/team/{hidden['id']}",
            json={"title": "Lead Advisor", "active": True},
            headers=admin.headers,
        )
    )
    assert updated["title"] == "Lead Advisor"
    assert len(ok(await client.get(f"{API}/team"))) == 2

    ok(await client.delete(f"{API}/admin/team/{hidden['id']}", headers=admin.headers), 204)
    assert len(ok(await client.get(f"{API}/team"))) == 1
