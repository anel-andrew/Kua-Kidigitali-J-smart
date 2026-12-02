from __future__ import annotations

import logging
from enum import StrEnum
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)


class ErrorCode(StrEnum):
    """Stable error codes for frontend Swahili localization (docs/API_CONTRACT.md)."""

    INVALID_OPERATION = "INVALID_OPERATION"
    UNAUTHENTICATED = "UNAUTHENTICATED"
    INVALID_CREDENTIALS = "INVALID_CREDENTIALS"
    FORBIDDEN = "FORBIDDEN"
    ACCOUNT_INACTIVE = "ACCOUNT_INACTIVE"
    CSRF_VALIDATION_FAILED = "CSRF_VALIDATION_FAILED"
    NOT_FOUND = "NOT_FOUND"
    CONFLICT = "CONFLICT"
    EMAIL_ALREADY_EXISTS = "EMAIL_ALREADY_EXISTS"
    STALE_REVISION = "STALE_REVISION"
    ALREADY_OWNED = "ALREADY_OWNED"
    VALIDATION_ERROR = "VALIDATION_ERROR"
    RATE_LIMITED = "RATE_LIMITED"
    PROVIDER_UNAVAILABLE = "PROVIDER_UNAVAILABLE"
    PAYMENT_REQUIRED = "PAYMENT_REQUIRED"
    PUBLISH_VALIDATION_FAILED = "PUBLISH_VALIDATION_FAILED"
    UNIT_LOCKED = "UNIT_LOCKED"
    FILE_TOO_LARGE = "FILE_TOO_LARGE"
    UNSUPPORTED_FILE_TYPE = "UNSUPPORTED_FILE_TYPE"
    ATTEMPTS_EXHAUSTED = "ATTEMPTS_EXHAUSTED"
    DEADLINE_PASSED = "DEADLINE_PASSED"
    ASSESSMENTS_INCOMPLETE = "ASSESSMENTS_INCOMPLETE"
    INVALID_SIGNATURE = "INVALID_SIGNATURE"
    INTERNAL_ERROR = "INTERNAL_ERROR"


class ErrorDetail(BaseModel):
    code: str
    message: str
    field_errors: dict[str, str] = Field(default_factory=dict)


class ErrorEnvelope(BaseModel):
    error: ErrorDetail


class AppError(Exception):
    """Domain/service error mapped deterministically to the shared API error envelope."""

    def __init__(
        self,
        *,
        status_code: int,
        code: ErrorCode | str,
        message: str,
        field_errors: dict[str, str] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = str(code)
        self.message = message
        self.field_errors = field_errors or {}
        self.headers = headers


def build_error_response(
    *,
    status_code: int,
    code: ErrorCode | str,
    message: str,
    field_errors: dict[str, str] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    payload = ErrorEnvelope(
        error=ErrorDetail(
            code=str(code),
            message=message,
            field_errors=field_errors or {},
        )
    )
    return JSONResponse(
        status_code=status_code,
        content=payload.model_dump(),
        headers=headers,
    )


_HTTP_STATUS_DEFAULT_CODES: dict[int, ErrorCode] = {
    status.HTTP_400_BAD_REQUEST: ErrorCode.INVALID_OPERATION,
    status.HTTP_401_UNAUTHORIZED: ErrorCode.UNAUTHENTICATED,
    status.HTTP_403_FORBIDDEN: ErrorCode.FORBIDDEN,
    status.HTTP_404_NOT_FOUND: ErrorCode.NOT_FOUND,
    status.HTTP_409_CONFLICT: ErrorCode.CONFLICT,
    status.HTTP_422_UNPROCESSABLE_CONTENT: ErrorCode.VALIDATION_ERROR,
    status.HTTP_429_TOO_MANY_REQUESTS: ErrorCode.RATE_LIMITED,
    status.HTTP_503_SERVICE_UNAVAILABLE: ErrorCode.PROVIDER_UNAVAILABLE,
}


def _extract_validation_field_errors(errors: list[dict[str, Any]]) -> dict[str, str]:
    field_errors: dict[str, str] = {}
    for err in errors:
        loc_parts = [
            str(part)
            for part in err.get("loc", ())
            if part not in ("body", "query", "path", "header")
        ]
        key = ".".join(loc_parts) if loc_parts else "request"
        if key not in field_errors:
            field_errors[key] = str(err.get("msg", "Invalid value."))
    return field_errors


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        return build_error_response(
            status_code=exc.status_code,
            code=exc.code,
            message=exc.message,
            field_errors=exc.field_errors,
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return build_error_response(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            code=ErrorCode.VALIDATION_ERROR,
            message="Request validation failed.",
            field_errors=_extract_validation_field_errors(list(exc.errors())),
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        default_code = _HTTP_STATUS_DEFAULT_CODES.get(exc.status_code, ErrorCode.INVALID_OPERATION)
        message = exc.detail if isinstance(exc.detail, str) else "Request failed."
        return build_error_response(
            status_code=exc.status_code,
            code=default_code,
            message=message,
            headers=dict(exc.headers) if exc.headers else None,
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        # Never log request bodies, headers, cookies, tokens, or secrets (SECURITY.md §8)
        logger.exception(
            "Unhandled error processing %s %s", request.method, request.url.path, exc_info=exc
        )
        return build_error_response(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code=ErrorCode.INTERNAL_ERROR,
            message="An unexpected internal error occurred.",
        )
