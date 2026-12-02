from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.core.permissions import UserRole
from app.core.security import normalize_email
from app.core.types import UTCDateTime


def _clean_name(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Name must not be blank.")
    return cleaned


def _clean_interests(values: list[str]) -> list[str]:
    cleaned: list[str] = []
    seen: set[str] = set()
    for item in values:
        tag = item.strip()
        if not tag:
            continue
        if len(tag) > 80:
            raise ValueError("Each interest tag must be at most 80 characters.")
        lowered = tag.lower()
        if lowered not in seen:
            seen.add(lowered)
            cleaned.append(tag)
    if len(cleaned) > 30:
        raise ValueError("At most 30 interests may be specified.")
    return cleaned


class User(BaseModel):
    """Shared API `User` DTO (never exposes password_hash)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    email: str
    role: UserRole
    active: bool
    interests: list[str]
    created_at: UTCDateTime


class AuthResponse(BaseModel):
    """Shared API `AuthResponse` DTO returned by login and refresh."""

    access_token: str
    expires_in: int
    user: User


class RegisterRequest(BaseModel):
    """Public self-registration payload (creates learners only)."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        return _clean_name(value)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: EmailStr) -> str:
        return normalize_email(str(value))


class LoginRequest(BaseModel):
    """Credentials payload for `POST /auth/login`."""

    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(min_length=1, max_length=256)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: EmailStr) -> str:
        return normalize_email(str(value))


class UpdateMeRequest(BaseModel):
    """Self-service profile update (`PATCH /me`). Role and active are forbidden here."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=200)
    interests: list[str] | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _clean_name(value)

    @field_validator("interests")
    @classmethod
    def validate_interests(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return _clean_interests(value)


class CreateUserRequest(BaseModel):
    """Super-admin user provisioning (`POST /users`, e.g. creating tutors)."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    email: EmailStr
    role: UserRole
    password: str | None = Field(default=None, min_length=8, max_length=128)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        return _clean_name(value)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: EmailStr) -> str:
        return normalize_email(str(value))


class UpdateUserRequest(BaseModel):
    """Super-admin user update (`PATCH /users/{id}`)."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=200)
    role: UserRole | None = None
    active: bool | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _clean_name(value)
