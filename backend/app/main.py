from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.utils import get_openapi

from app.api.v1.router import HealthResponse, api_v1_router
from app.core.config import Settings, get_settings
from app.core.errors import ErrorDetail, ErrorEnvelope, register_exception_handlers
from app.database.session import dispose_engine, ensure_compatible_event_loop


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    # Fail at startup (not with a 500 per request) if psycopg async cannot run on this loop.
    ensure_compatible_event_loop(_app.state.settings.database_url)
    yield
    await dispose_engine()


def create_app(settings_override: Settings | None = None) -> FastAPI:
    settings = settings_override or get_settings()

    app = FastAPI(
        title=settings.project_name,
        version="0.1.0",
        description=(
            "Kua Kidijitali backend API (Blueprint v4). "
            "Enforces server-side role, ownership, entitlement, and unit sequence invariants."
        ),
        openapi_url=f"{settings.api_v1_prefix}/openapi.json",
        docs_url=f"{settings.api_v1_prefix}/docs",
        redoc_url=f"{settings.api_v1_prefix}/redoc",
        lifespan=lifespan,
        responses={
            400: {"model": ErrorEnvelope, "description": "Invalid operation"},
            401: {"model": ErrorEnvelope, "description": "Unauthenticated"},
            403: {"model": ErrorEnvelope, "description": "Forbidden (role / scope / CSRF)"},
            404: {"model": ErrorEnvelope, "description": "Resource not found"},
            409: {"model": ErrorEnvelope, "description": "Conflict"},
            422: {"model": ErrorEnvelope, "description": "Validation error"},
            429: {"model": ErrorEnvelope, "description": "Rate limit exceeded"},
            503: {"model": ErrorEnvelope, "description": "External provider unavailable"},
        },
    )

    app.state.settings = settings

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "Idempotency-Key",
            settings.csrf_header_name,
        ],
    )

    register_exception_handlers(app)

    @app.get(
        "/health",
        response_model=HealthResponse,
        tags=["system"],
        summary="Service health check",
    )
    async def root_health_check() -> HealthResponse:
        return HealthResponse(status="ok")

    app.include_router(api_v1_router, prefix=settings.api_v1_prefix)

    def custom_openapi() -> dict[str, Any]:
        if app.openapi_schema:
            return app.openapi_schema
        schema = get_openapi(
            title=app.title,
            version=app.version,
            description=app.description,
            routes=app.routes,
        )
        components = schema.setdefault("components", {}).setdefault("schemas", {})
        error_detail_schema = ErrorDetail.model_json_schema(
            ref_template="#/components/schemas/{model}"
        )
        error_detail_schema.pop("$defs", None)
        error_envelope_schema = ErrorEnvelope.model_json_schema(
            ref_template="#/components/schemas/{model}"
        )
        error_envelope_schema.pop("$defs", None)
        components["ErrorDetail"] = error_detail_schema
        components["ErrorEnvelope"] = error_envelope_schema
        # Remove FastAPI's unused default validation schemas since 422 uses ErrorEnvelope.
        components.pop("HTTPValidationError", None)
        components.pop("ValidationError", None)
        for path_item in schema.get("paths", {}).values():
            for operation in path_item.values():
                if not isinstance(operation, dict):
                    continue
                responses = operation.get("responses", {})
                if "422" in responses:
                    responses["422"] = {
                        "description": "Validation error",
                        "content": {
                            "application/json": {
                                "schema": {"$ref": "#/components/schemas/ErrorEnvelope"}
                            }
                        },
                    }
        app.openapi_schema = schema
        return app.openapi_schema

    app.openapi = custom_openapi  # type: ignore[method-assign]
    return app


app = create_app()
