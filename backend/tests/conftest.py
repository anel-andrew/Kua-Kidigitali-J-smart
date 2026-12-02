from __future__ import annotations

import asyncio
import os
import sys
import uuid
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool, StaticPool

from app.core.config import Settings, get_settings
from app.core.permissions import UserRole
from app.core.security import auth_rate_limiter, create_access_token, hash_password
from app.database import models as _models  # noqa: F401  (registers every model)
from app.database.base import Base
from app.database.session import engine_kwargs_for, get_db
from app.main import create_app
from app.modules.auth.models import User

if sys.platform == "win32":
    # Defined only on Windows: pytest-asyncio rejects an implemented hook that returns None,
    # and without the hook other platforms keep the plugin's default event loop.
    def pytest_asyncio_loop_factories(config: Any, item: Any) -> dict[str, Any]:
        """Run async tests on a SelectorEventLoop on Windows.

        psycopg's async mode does not support the Windows default ProactorEventLoop, so tests
        against PostgreSQL (TEST_DATABASE_URL) would otherwise fail on Windows.
        """
        return {"selector": asyncio.SelectorEventLoop}


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    return Settings(
        environment="test",
        database_url=os.environ.get("TEST_DATABASE_URL", "sqlite+aiosqlite:///:memory:"),
        secret_key="test-only-secret-key-at-least-thirty-two-bytes-long",
        cookie_secure=False,
        cors_origins="http://localhost:3000,https://app.kuakidijitali.example",
        auth_rate_limit_per_minute=20,
        local_storage_dir=str(tmp_path / "storage"),
        public_api_base_url="http://testserver",
    )


@pytest.fixture(autouse=True)
def reset_rate_limiter() -> None:
    auth_rate_limiter.reset()


@pytest.fixture
async def async_engine(test_settings: Settings) -> AsyncGenerator[AsyncEngine, None]:
    url = test_settings.database_url
    kwargs: dict[str, Any] = {}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
        kwargs["poolclass"] = StaticPool
    else:
        kwargs["poolclass"] = NullPool

    kwargs.update(engine_kwargs_for(url))
    engine = create_async_engine(url, **kwargs)

    if url.startswith("sqlite"):

        @event.listens_for(engine.sync_engine, "connect")
        def _set_sqlite_pragma(dbapi_connection: Any, _connection_record: Any) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    yield engine

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest.fixture
def session_factory(async_engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(
        bind=async_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )


@pytest.fixture
async def db_session(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncGenerator[AsyncSession, None]:
    async with session_factory() as session:
        yield session


@pytest.fixture
async def client(
    test_settings: Settings,
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncGenerator[AsyncClient, None]:
    app = create_app(settings_override=test_settings)

    async def _override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_settings] = lambda: test_settings

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac


async def create_synthetic_user(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    name: str,
    email: str,
    role: UserRole,
    password: str | None = "StrongPass#2026",
    active: bool = True,
    interests: list[str] | None = None,
) -> User:
    async with session_factory() as session:
        user = User(
            name=name,
            email=email.strip().lower(),
            password_hash=hash_password(password) if password is not None else None,
            role=role,
            active=active,
            interests=interests or [],
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)
        return user


def auth_headers_for(user: User, settings: Settings) -> dict[str, str]:
    token, _ = create_access_token(user_id=user.id, role=user.role.value, settings=settings)
    return {"Authorization": f"Bearer {token}"}


@dataclass
class Person:
    id: uuid.UUID
    headers: dict[str, str]


@pytest.fixture
async def people(
    session_factory: async_sessionmaker[AsyncSession], test_settings: Settings
) -> dict[str, Person]:
    """One synthetic user per role, plus a second tutor and learner for scope checks."""
    specs = {
        "admin": UserRole.SUPER_ADMIN,
        "tutor": UserRole.TUTOR,
        "tutor2": UserRole.TUTOR,
        "learner": UserRole.LEARNER,
        "learner2": UserRole.LEARNER,
    }
    result: dict[str, Person] = {}
    for key, role in specs.items():
        user = await create_synthetic_user(
            session_factory, name=key.title(), email=f"{key}@example.com", role=role
        )
        result[key] = Person(id=user.id, headers=auth_headers_for(user, test_settings))
    return result
