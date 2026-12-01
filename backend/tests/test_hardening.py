"""Regression tests for the code-review fixes (commit timing, UTC, session family, config)."""

from __future__ import annotations

import asyncio
import sys
from collections.abc import AsyncGenerator
from datetime import datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.permissions import UserRole
from app.core.security import SlidingWindowRateLimiter
from app.database.session import ensure_compatible_event_loop, get_db
from app.main import create_app
from app.modules.auth.models import User
from tests.conftest import create_synthetic_user


async def test_failed_commit_never_returns_success(
    test_settings: Settings,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """A commit failure must surface as an error, not a 2xx for rolled-back data."""
    app = create_app(settings_override=test_settings)

    async def _failing_commit_db() -> AsyncGenerator[AsyncSession, None]:
        async with session_factory() as session:
            try:
                yield session
                raise RuntimeError("simulated commit failure")
            except Exception:
                await session.rollback()
                raise

    app.dependency_overrides[get_db] = _failing_commit_db
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        res = await ac.post(
            "/api/v1/auth/register",
            json={"name": "Neema", "email": "neema@example.com", "password": "NeemaPass#2026"},
        )

    assert res.status_code == 500
    async with session_factory() as session:
        count = await session.scalar(select(func.count()).select_from(User))
    assert count == 0


async def test_timestamps_are_serialized_in_utc(client: AsyncClient) -> None:
    res = await client.post(
        "/api/v1/auth/register",
        json={"name": "Baraka", "email": "baraka@example.com", "password": "BarakaPass#2026"},
    )
    assert res.status_code == 201
    created_at = datetime.fromisoformat(res.json()["created_at"])
    assert created_at.utcoffset() == timedelta(0)


async def test_refresh_replay_revokes_access_tokens_of_rotated_sessions(
    client: AsyncClient,
    test_settings: Settings,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    await create_synthetic_user(
        session_factory,
        name="Rehema Learner",
        email="rehema@example.com",
        role=UserRole.LEARNER,
        password="RehemaSecure#Password1",
    )
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "rehema@example.com", "password": "RehemaSecure#Password1"},
    )
    assert login.status_code == 200
    login_access_token = login.json()["access_token"]
    initial_refresh = client.cookies.get(test_settings.refresh_cookie_name)
    csrf = client.cookies.get(test_settings.csrf_cookie_name) or ""

    rotated = await client.post(
        "/api/v1/auth/refresh", headers={test_settings.csrf_header_name: csrf}
    )
    assert rotated.status_code == 200
    rotated_csrf = client.cookies.get(test_settings.csrf_cookie_name) or ""

    # The login access token is bound to the (now rotated) first session and still works.
    before = await client.get(
        "/api/v1/me", headers={"Authorization": f"Bearer {login_access_token}"}
    )
    assert before.status_code == 200

    # Replaying the first refresh token signals theft: the whole session family is revoked.
    client.cookies.set(
        test_settings.refresh_cookie_name,
        initial_refresh or "",
        path=f"{test_settings.api_v1_prefix}/auth",
    )
    replay = await client.post(
        "/api/v1/auth/refresh", headers={test_settings.csrf_header_name: rotated_csrf}
    )
    assert replay.status_code == 401

    after = await client.get(
        "/api/v1/me", headers={"Authorization": f"Bearer {login_access_token}"}
    )
    assert after.status_code == 401


def test_secret_key_has_no_hardcoded_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SECRET_KEY", raising=False)

    first = Settings(_env_file=None)
    second = Settings(_env_file=None)
    assert len(first.secret_key) >= 32
    assert first.secret_key != second.secret_key

    with pytest.raises(ValueError, match="set explicitly"):
        Settings(_env_file=None, environment="production", cookie_secure=True)

    # An explicitly set but short/empty secret is rejected in every environment.
    with pytest.raises(ValueError, match="at least 32"):
        Settings(_env_file=None, secret_key="")

    monkeypatch.setenv("SECRET_KEY", "an-explicit-production-secret-with-plenty-of-entropy")
    configured = Settings(_env_file=None, environment="production", cookie_secure=True)
    assert configured.secret_key.startswith("an-explicit")


def test_rate_limiter_sweeps_stale_keys() -> None:
    limiter = SlidingWindowRateLimiter()
    limiter._SWEEP_EVERY = 10
    for i in range(200):
        limiter.check(f"10.0.0.{i}:/api/v1/auth/login", limit=5, window_seconds=0.0)
    assert len(limiter._hits) <= limiter._SWEEP_EVERY


@pytest.mark.skipif(sys.platform != "win32", reason="ProactorEventLoop is Windows-only")
def test_proactor_loop_with_psycopg_fails_fast() -> None:
    async def _check() -> None:
        ensure_compatible_event_loop("postgresql+psycopg://u@localhost/db")

    with pytest.raises(RuntimeError, match="SelectorEventLoop"):
        asyncio.run(_check(), loop_factory=asyncio.ProactorEventLoop)

    # The selector loop and non-psycopg URLs are accepted.
    asyncio.run(_check(), loop_factory=asyncio.SelectorEventLoop)
    asyncio.run(_run_sqlite_check(), loop_factory=asyncio.ProactorEventLoop)


async def _run_sqlite_check() -> None:
    ensure_compatible_event_loop("sqlite+aiosqlite:///:memory:")
