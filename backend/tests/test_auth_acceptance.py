from __future__ import annotations

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.errors import ErrorCode
from app.core.permissions import UserRole
from tests.conftest import auth_headers_for, create_synthetic_user


async def test_register_normalizes_email_and_creates_learner_only(client: AsyncClient) -> None:
    res = await client.post(
        "/api/v1/auth/register",
        json={
            "name": "  Amina Juma  ",
            "email": "  Amina.Juma@Example.COM ",
            "password": "SafePassword!2026",
        },
    )
    assert res.status_code == 201
    body = res.json()
    assert body["name"] == "Amina Juma"
    assert body["email"] == "amina.juma@example.com"
    assert body["role"] == "learner"
    assert body["active"] is True
    assert body["interests"] == []
    assert "password_hash" not in body
    assert "password" not in body

    # Duplicate email (even with different casing/spaces) returns 409
    dup = await client.post(
        "/api/v1/auth/register",
        json={
            "name": "Another Name",
            "email": "amina.juma@example.com",
            "password": "SafePassword!2026",
        },
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == ErrorCode.EMAIL_ALREADY_EXISTS


async def test_invalid_credentials_return_generic_401(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    await create_synthetic_user(
        session_factory,
        name="Baraka Mwangi",
        email="baraka@example.com",
        role=UserRole.LEARNER,
        password="CorrectHorse#Battery9",
    )
    # Tutor provisioned without password yet
    await create_synthetic_user(
        session_factory,
        name="Neema Tutor",
        email="neema.tutor@example.com",
        role=UserRole.TUTOR,
        password=None,
    )

    wrong_pw = await client.post(
        "/api/v1/auth/login",
        json={"email": "baraka@example.com", "password": "wrong"},
    )
    unknown_email = await client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "wrong"},
    )
    unset_pw = await client.post(
        "/api/v1/auth/login",
        json={"email": "neema.tutor@example.com", "password": "any-password"},
    )

    for resp in (wrong_pw, unknown_email, unset_pw):
        assert resp.status_code == 401
        err = resp.json()["error"]
        assert err["code"] == ErrorCode.INVALID_CREDENTIALS
        assert err["message"] == "Invalid email or password."


async def test_learner_cannot_self_promote(
    client: AsyncClient,
    test_settings: Settings,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # 1. Passing `role` during self-registration is rejected
    reg_attempt = await client.post(
        "/api/v1/auth/register",
        json={
            "name": "Escalation Attempt",
            "email": "escalate@example.com",
            "password": "SafePassword!2026",
            "role": "super_admin",
        },
    )
    assert reg_attempt.status_code == 422

    learner = await create_synthetic_user(
        session_factory,
        name="Juma Learner",
        email="juma@example.com",
        role=UserRole.LEARNER,
    )
    headers = auth_headers_for(learner, test_settings)

    # 2. PATCH /me with role is rejected and role stays learner
    patch_me_role = await client.patch(
        "/api/v1/me",
        headers=headers,
        json={"name": "Juma Updated", "role": "super_admin"},
    )
    assert patch_me_role.status_code == 422

    # Valid PATCH /me updates name and interests only
    patch_me_ok = await client.patch(
        "/api/v1/me",
        headers=headers,
        json={"name": "JumaHodari", "interests": ["Masoko", " Biashara ", "masoko"]},
    )
    assert patch_me_ok.status_code == 200
    assert patch_me_ok.json()["role"] == "learner"
    assert patch_me_ok.json()["interests"] == ["Masoko", "Biashara"]

    # 3. PATCH /users/{id} by learner is forbidden (403)
    patch_users = await client.patch(
        f"/api/v1/users/{learner.id}",
        headers=headers,
        json={"role": "super_admin"},
    )
    assert patch_users.status_code == 403
    assert patch_users.json()["error"]["code"] == ErrorCode.FORBIDDEN

    me_check = await client.get("/api/v1/me", headers=headers)
    assert me_check.status_code == 200
    assert me_check.json()["role"] == "learner"


async def test_refresh_rotation_csrf_and_replay_rejection(
    client: AsyncClient,
    test_settings: Settings,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    await create_synthetic_user(
        session_factory,
        name="Zawadi Learner",
        email="zawadi@example.com",
        role=UserRole.LEARNER,
        password="ZawadiSecure#Password1",
    )

    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": "zawadi@example.com", "password": "ZawadiSecure#Password1"},
    )
    assert login_res.status_code == 200
    set_cookie_headers = login_res.headers.get_list("set-cookie")
    assert any(
        "HttpOnly" in header and test_settings.refresh_cookie_name in header
        for header in set_cookie_headers
    )

    initial_refresh = client.cookies.get(test_settings.refresh_cookie_name)
    initial_csrf = client.cookies.get(test_settings.csrf_cookie_name)
    assert initial_refresh
    assert initial_csrf

    # Refresh without CSRF header -> 403 CSRF_VALIDATION_FAILED
    no_csrf = await client.post("/api/v1/auth/refresh")
    assert no_csrf.status_code == 403
    assert no_csrf.json()["error"]["code"] == ErrorCode.CSRF_VALIDATION_FAILED

    # Refresh with wrong Origin -> 403 CSRF_VALIDATION_FAILED
    bad_origin = await client.post(
        "/api/v1/auth/refresh",
        headers={
            test_settings.csrf_header_name: initial_csrf,
            "Origin": "https://attacker.example",
        },
    )
    assert bad_origin.status_code == 403
    assert bad_origin.json()["error"]["code"] == ErrorCode.CSRF_VALIDATION_FAILED

    # Valid refresh rotates refresh token and CSRF cookie
    refresh_ok = await client.post(
        "/api/v1/auth/refresh",
        headers={
            test_settings.csrf_header_name: initial_csrf,
            "Origin": "http://localhost:3000",
        },
    )
    assert refresh_ok.status_code == 200
    rotated_access_token = refresh_ok.json()["access_token"]
    rotated_refresh = client.cookies.get(test_settings.refresh_cookie_name)
    rotated_csrf = client.cookies.get(test_settings.csrf_cookie_name)
    assert rotated_refresh != initial_refresh
    assert rotated_csrf != initial_csrf

    # Replay the old refresh token -> rejected with 401 AND revokes active sessions for the user
    client.cookies.set(
        test_settings.refresh_cookie_name,
        initial_refresh,
        path=f"{test_settings.api_v1_prefix}/auth",
    )
    replay_res = await client.post(
        "/api/v1/auth/refresh",
        headers={test_settings.csrf_header_name: rotated_csrf or ""},
    )
    assert replay_res.status_code == 401
    assert replay_res.json()["error"]["code"] == ErrorCode.UNAUTHENTICATED

    # Descendant session and access token are also revoked after replay detection
    client.cookies.set(
        test_settings.refresh_cookie_name,
        rotated_refresh or "",
        path=f"{test_settings.api_v1_prefix}/auth",
    )
    post_breach_refresh = await client.post(
        "/api/v1/auth/refresh",
        headers={test_settings.csrf_header_name: rotated_csrf or ""},
    )
    assert post_breach_refresh.status_code == 401

    post_breach_me = await client.get(
        "/api/v1/me",
        headers={"Authorization": f"Bearer {rotated_access_token}"},
    )
    assert post_breach_me.status_code == 401


async def test_logout_revokes_session_and_access_token(
    client: AsyncClient,
    test_settings: Settings,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    await create_synthetic_user(
        session_factory,
        name="Faraja Learner",
        email="faraja@example.com",
        role=UserRole.LEARNER,
        password="FarajaPassword#2026",
    )
    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": "faraja@example.com", "password": "FarajaPassword#2026"},
    )
    access_token = login_res.json()["access_token"]
    saved_refresh = client.cookies.get(test_settings.refresh_cookie_name) or ""
    saved_csrf = client.cookies.get(test_settings.csrf_cookie_name) or ""

    logout_res = await client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert logout_res.status_code == 204

    # Access token tied to the logged-out session is immediately rejected
    after_logout_me = await client.get(
        "/api/v1/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert after_logout_me.status_code == 401

    # Refresh token from the logged-out session is also rejected
    client.cookies.set(
        test_settings.refresh_cookie_name,
        saved_refresh,
        path=f"{test_settings.api_v1_prefix}/auth",
    )
    client.cookies.set(test_settings.csrf_cookie_name, saved_csrf, path="/")
    after_logout_refresh = await client.post(
        "/api/v1/auth/refresh",
        headers={test_settings.csrf_header_name: saved_csrf},
    )
    assert after_logout_refresh.status_code == 401


async def test_only_super_admin_manages_users_and_deactivates_accounts(
    client: AsyncClient,
    test_settings: Settings,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    admin = await create_synthetic_user(
        session_factory,
        name="Platform Admin",
        email="admin@example.com",
        role=UserRole.SUPER_ADMIN,
    )
    tutor = await create_synthetic_user(
        session_factory,
        name="Existing Tutor",
        email="tutor@example.com",
        role=UserRole.TUTOR,
    )
    learner = await create_synthetic_user(
        session_factory,
        name="Existing Learner",
        email="learner@example.com",
        role=UserRole.LEARNER,
        password="LearnerPassword#2026",
    )

    admin_headers = auth_headers_for(admin, test_settings)
    tutor_headers = auth_headers_for(tutor, test_settings)
    learner_headers = auth_headers_for(learner, test_settings)

    # Tutor and learner cannot list or create users (including tutors)
    for forbidden_headers in (tutor_headers, learner_headers):
        list_forbidden = await client.get("/api/v1/users", headers=forbidden_headers)
        assert list_forbidden.status_code == 403

        create_forbidden = await client.post(
            "/api/v1/users",
            headers=forbidden_headers,
            json={"name": "Unauthorized Tutor", "email": "unauth@example.com", "role": "tutor"},
        )
        assert create_forbidden.status_code == 403

    # Super admin creates a tutor without password (contract baseline) and one with initial password
    created_no_pw = await client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={"name": "Mwalimu Halima", "email": "Halima@Example.com", "role": "tutor"},
    )
    assert created_no_pw.status_code == 201
    assert created_no_pw.json()["role"] == "tutor"
    assert created_no_pw.json()["email"] == "halima@example.com"

    created_with_pw = await client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={
            "name": "Mwalimu Daudi",
            "email": "daudi@example.com",
            "role": "tutor",
            "password": "DaudiInitial#Password9",
        },
    )
    assert created_with_pw.status_code == 201
    tutor_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "daudi@example.com", "password": "DaudiInitial#Password9"},
    )
    assert tutor_login.status_code == 200
    assert tutor_login.json()["user"]["role"] == "tutor"

    # Paginated search on GET /users
    search_res = await client.get(
        "/api/v1/users?page=1&page_size=10&search=mwalimu",
        headers=admin_headers,
    )
    assert search_res.status_code == 200
    paged = search_res.json()
    assert paged["total"] == 2
    assert len(paged["items"]) == 2

    # Super admin cannot deactivate or demote themselves
    self_deactivate = await client.patch(
        f"/api/v1/users/{admin.id}",
        headers=admin_headers,
        json={"active": False},
    )
    assert self_deactivate.status_code == 400
    assert self_deactivate.json()["error"]["code"] == ErrorCode.INVALID_OPERATION

    # Deactivating a learner immediately denies Bearer access, refresh, and login
    learner_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "learner@example.com", "password": "LearnerPassword#2026"},
    )
    assert learner_login.status_code == 200
    learner_csrf = client.cookies.get(test_settings.csrf_cookie_name) or ""

    deactivate_res = await client.patch(
        f"/api/v1/users/{learner.id}",
        headers=admin_headers,
        json={"active": False},
    )
    assert deactivate_res.status_code == 200
    assert deactivate_res.json()["active"] is False

    denied_me = await client.get("/api/v1/me", headers=learner_headers)
    assert denied_me.status_code == 403
    assert denied_me.json()["error"]["code"] == ErrorCode.ACCOUNT_INACTIVE

    denied_refresh = await client.post(
        "/api/v1/auth/refresh",
        headers={test_settings.csrf_header_name: learner_csrf},
    )
    assert denied_refresh.status_code == 401

    denied_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "learner@example.com", "password": "LearnerPassword#2026"},
    )
    assert denied_login.status_code == 401
    assert denied_login.json()["error"]["code"] == ErrorCode.INVALID_CREDENTIALS


async def test_auth_rate_limiting_returns_429(client: AsyncClient) -> None:
    for _ in range(20):
        res = await client.post(
            "/api/v1/auth/login",
            json={"email": "ratelimit@example.com", "password": "wrong"},
        )
        assert res.status_code == 401

    throttled = await client.post(
        "/api/v1/auth/login",
        json={"email": "ratelimit@example.com", "password": "wrong"},
    )
    assert throttled.status_code == 429
    assert throttled.json()["error"]["code"] == ErrorCode.RATE_LIMITED
    assert "retry-after" in throttled.headers
