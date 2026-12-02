from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from pathlib import Path

import pytest
from httpx import AsyncClient

from app.core.config import Settings
from app.core.errors import AppError, ErrorCode
from app.core.permissions import (
    UserRole,
    ensure_entitled,
    ensure_owner_or_admin,
    ensure_tutor_scope,
    ensure_unit_unlocked,
)
from app.main import create_app


@dataclass
class DummyActor:
    id: uuid.UUID
    role: UserRole
    active: bool = True


async def test_health_endpoints(client: AsyncClient) -> None:
    root_res = await client.get("/health")
    assert root_res.status_code == 200
    assert root_res.json() == {"status": "ok"}

    v1_res = await client.get("/api/v1/health")
    assert v1_res.status_code == 200
    assert v1_res.json() == {"status": "ok"}


async def test_error_envelope_shapes(client: AsyncClient) -> None:
    # 404 Not Found
    not_found = await client.get("/api/v1/does-not-exist")
    assert not_found.status_code == 404
    body_404 = not_found.json()
    assert body_404["error"]["code"] == ErrorCode.NOT_FOUND
    assert body_404["error"]["field_errors"] == {}

    # 401 Unauthenticated
    unauth = await client.get("/api/v1/me")
    assert unauth.status_code == 401
    body_401 = unauth.json()
    assert body_401["error"]["code"] == ErrorCode.UNAUTHENTICATED

    # 422 Validation Error with field_errors
    invalid = await client.post(
        "/api/v1/auth/register",
        json={"name": "", "email": "not-an-email", "password": "short"},
    )
    assert invalid.status_code == 422
    body_422 = invalid.json()
    assert body_422["error"]["code"] == ErrorCode.VALIDATION_ERROR
    assert set(body_422["error"]["field_errors"].keys()) == {"name", "email", "password"}


async def test_cors_allows_explicit_origins_only(client: AsyncClient) -> None:
    allowed = await client.options(
        "/api/v1/auth/login",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:3000"
    assert allowed.headers.get("access-control-allow-credentials") == "true"

    disallowed = await client.options(
        "/api/v1/auth/login",
        headers={
            "Origin": "https://evil.example",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert "access-control-allow-origin" not in disallowed.headers


def test_settings_forbids_wildcard_cors_and_weak_production_config() -> None:
    with pytest.raises(ValueError, match="Wildcard"):
        Settings(cors_origins="*")

    with pytest.raises(ValueError, match="COOKIE_SECURE"):
        Settings(
            environment="production",
            cookie_secure=False,
            secret_key="a-very-strong-production-secret-key-with-sufficient-entropy",
        )

    with pytest.raises(ValueError, match="SECRET_KEY"):
        Settings(
            environment="production",
            cookie_secure=True,
            secret_key="change-me",
        )


def test_shared_permission_helpers() -> None:
    admin = DummyActor(id=uuid.uuid4(), role=UserRole.SUPER_ADMIN)
    assigned_tutor = DummyActor(id=uuid.uuid4(), role=UserRole.TUTOR)
    unassigned_tutor = DummyActor(id=uuid.uuid4(), role=UserRole.TUTOR)
    learner = DummyActor(id=uuid.uuid4(), role=UserRole.LEARNER)
    other_learner = DummyActor(id=uuid.uuid4(), role=UserRole.LEARNER)
    inactive = DummyActor(id=uuid.uuid4(), role=UserRole.LEARNER, active=False)

    # Ownership
    ensure_owner_or_admin(learner, learner.id)
    ensure_owner_or_admin(admin, learner.id)
    with pytest.raises(AppError) as exc_info:
        ensure_owner_or_admin(other_learner, learner.id)
    assert exc_info.value.status_code == 403

    # Inactive user rejected everywhere
    with pytest.raises(AppError) as exc_info:
        ensure_owner_or_admin(inactive, inactive.id)
    assert exc_info.value.code == ErrorCode.ACCOUNT_INACTIVE

    # Tutor assignment scope
    ensure_tutor_scope(admin, assigned_tutor_ids=[assigned_tutor.id])
    ensure_tutor_scope(assigned_tutor, assigned_tutor_ids=[assigned_tutor.id])
    with pytest.raises(AppError):
        ensure_tutor_scope(unassigned_tutor, assigned_tutor_ids=[assigned_tutor.id])
    with pytest.raises(AppError):
        ensure_tutor_scope(learner, assigned_tutor_ids=[assigned_tutor.id])

    # Entitlement & sequential unit lock
    ensure_entitled(learner, is_enrolled=True)
    with pytest.raises(AppError):
        ensure_entitled(learner, is_enrolled=False)

    ensure_unit_unlocked(learner, is_enrolled=True, is_unlocked=True)
    ensure_unit_unlocked(
        assigned_tutor,
        is_enrolled=False,
        is_unlocked=False,
        assigned_tutor_ids=[assigned_tutor.id],
    )
    with pytest.raises(AppError):
        ensure_unit_unlocked(learner, is_enrolled=True, is_unlocked=False)


def test_committed_openapi_schema_matches_live_app() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    openapi_file = repo_root / "docs" / "openapi.json"
    assert openapi_file.exists(), "docs/openapi.json must be committed"

    committed = json.loads(openapi_file.read_text(encoding="utf-8"))
    live = create_app().openapi()
    assert committed == live


def test_committed_postman_collection_matches_openapi() -> None:
    """docs/postman is generated from docs/openapi.json; re-run scripts/export_postman.py."""
    from scripts.export_postman import COLLECTION, OPENAPI, build_collection

    spec = json.loads(OPENAPI.read_text(encoding="utf-8"))
    committed = json.loads(COLLECTION.read_text(encoding="utf-8"))
    assert committed == build_collection(spec)
