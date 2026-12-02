from __future__ import annotations

import hashlib
import hmac
import secrets
import time
import uuid
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

import jwt
from fastapi import Depends, Request, Response, status
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

from app.core.config import Settings, get_settings
from app.core.errors import AppError, ErrorCode

_password_hasher = PasswordHash((Argon2Hasher(),))
# Precomputed dummy Argon2id hash so login runs constant-work verification when an account
# does not exist or has no password set yet, preventing timing-based account enumeration.
_DUMMY_PASSWORD_HASH = _password_hasher.hash("dummy-timing-equalization-secret-value")


def normalize_email(email: str) -> str:
    """Normalize email (trim + lowercase) before lookup and uniqueness checks."""
    return email.strip().lower()


def hash_password(plain_password: str) -> str:
    return _password_hasher.hash(plain_password)


def verify_password(plain_password: str, password_hash: str | None) -> bool:
    if not password_hash:
        _password_hasher.verify(plain_password, _DUMMY_PASSWORD_HASH)
        return False
    return _password_hasher.verify(plain_password, password_hash)


def generate_opaque_token() -> str:
    """Generate a high-entropy URL-safe opaque token (256 bits)."""
    return secrets.token_urlsafe(32)


def hash_token(raw_token: str) -> str:
    """Hash a refresh token with SHA-256 before persistence or lookup."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_access_token(
    *,
    user_id: uuid.UUID,
    role: str,
    session_id: uuid.UUID | None = None,
    settings: Settings | None = None,
) -> tuple[str, int]:
    cfg = settings or get_settings()
    now = datetime.now(UTC)
    expires_at = now + timedelta(seconds=cfg.access_token_expire_seconds)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "role": role,
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    if session_id is not None:
        payload["sid"] = str(session_id)
    token = jwt.encode(payload, cfg.secret_key, algorithm=cfg.jwt_algorithm)
    return token, cfg.access_token_expire_seconds


def decode_access_token(token: str, *, settings: Settings | None = None) -> dict[str, Any]:
    cfg = settings or get_settings()
    try:
        payload = jwt.decode(
            token,
            cfg.secret_key,
            algorithms=[cfg.jwt_algorithm],
            options={"require": ["sub", "role", "type", "exp", "iat"]},
        )
    except jwt.PyJWTError as exc:
        raise AppError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code=ErrorCode.UNAUTHENTICATED,
            message="Invalid or expired access token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    if payload.get("type") != "access":
        raise AppError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code=ErrorCode.UNAUTHENTICATED,
            message="Invalid token type.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return payload


def set_auth_cookies(
    response: Response,
    *,
    refresh_token: str,
    csrf_token: str,
    settings: Settings | None = None,
) -> None:
    cfg = settings or get_settings()
    max_age = cfg.refresh_token_expire_days * 86400

    response.set_cookie(
        key=cfg.refresh_cookie_name,
        value=refresh_token,
        max_age=max_age,
        httponly=True,
        secure=cfg.cookie_secure,
        samesite=cfg.cookie_samesite,
        path=f"{cfg.api_v1_prefix}/auth",
        domain=cfg.cookie_domain,
    )
    response.set_cookie(
        key=cfg.csrf_cookie_name,
        value=csrf_token,
        max_age=max_age,
        httponly=False,
        secure=cfg.cookie_secure,
        samesite=cfg.cookie_samesite,
        path="/",
        domain=cfg.cookie_domain,
    )


def clear_auth_cookies(response: Response, *, settings: Settings | None = None) -> None:
    cfg = settings or get_settings()
    response.delete_cookie(
        key=cfg.refresh_cookie_name,
        path=f"{cfg.api_v1_prefix}/auth",
        domain=cfg.cookie_domain,
        secure=cfg.cookie_secure,
        httponly=True,
        samesite=cfg.cookie_samesite,
    )
    response.delete_cookie(
        key=cfg.csrf_cookie_name,
        path="/",
        domain=cfg.cookie_domain,
        secure=cfg.cookie_secure,
        httponly=False,
        samesite=cfg.cookie_samesite,
    )


def verify_csrf(request: Request, *, settings: Settings | None = None) -> None:
    """Enforce double-submit CSRF cookie/header and Origin check on cookie auth endpoints."""
    cfg = settings or get_settings()

    origin = request.headers.get("origin")
    if origin:
        normalized_origin = origin.strip().rstrip("/")
        if normalized_origin not in cfg.cors_origin_list:
            raise AppError(
                status_code=status.HTTP_403_FORBIDDEN,
                code=ErrorCode.CSRF_VALIDATION_FAILED,
                message="Cross-origin request rejected.",
            )

    csrf_cookie = request.cookies.get(cfg.csrf_cookie_name)
    csrf_header = request.headers.get(cfg.csrf_header_name)
    if not csrf_cookie or not csrf_header:
        raise AppError(
            status_code=status.HTTP_403_FORBIDDEN,
            code=ErrorCode.CSRF_VALIDATION_FAILED,
            message="CSRF token missing.",
        )

    if not hmac.compare_digest(csrf_cookie, csrf_header):
        raise AppError(
            status_code=status.HTTP_403_FORBIDDEN,
            code=ErrorCode.CSRF_VALIDATION_FAILED,
            message="CSRF token mismatch.",
        )


class SlidingWindowRateLimiter:
    """In-memory sliding-window rate limiter for auth endpoints (429 RATE_LIMITED)."""

    _SWEEP_EVERY = 1000  # checks between sweeps of stale keys (bounds memory per process)

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._checks_since_sweep = 0

    def reset(self) -> None:
        self._hits.clear()
        self._checks_since_sweep = 0

    def _sweep(self, cutoff: float) -> None:
        stale = [key for key, hits in self._hits.items() if not hits or hits[-1] <= cutoff]
        for key in stale:
            del self._hits[key]

    def check(self, key: str, *, limit: int, window_seconds: float = 60.0) -> None:
        now = time.monotonic()
        cutoff = now - window_seconds
        self._checks_since_sweep += 1
        if self._checks_since_sweep >= self._SWEEP_EVERY:
            self._checks_since_sweep = 0
            self._sweep(cutoff)
        bucket = self._hits[key]
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= limit:
            retry_after = max(1, int(window_seconds - (now - bucket[0])))
            raise AppError(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                code=ErrorCode.RATE_LIMITED,
                message="Too many authentication attempts. Please try again shortly.",
                headers={"Retry-After": str(retry_after)},
            )
        bucket.append(now)


auth_rate_limiter = SlidingWindowRateLimiter()


def enforce_auth_rate_limit(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    client_host = request.client.host if request.client else "unknown"
    key = f"{client_host}:{request.url.path}"
    auth_rate_limiter.check(
        key,
        limit=settings.auth_rate_limit_per_minute,
        window_seconds=60.0,
    )
