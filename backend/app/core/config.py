from __future__ import annotations

import secrets
from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded strictly from environment variables / local .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    project_name: str = "Kua Kidijitali API"
    api_v1_prefix: str = "/api/v1"
    environment: Literal["local", "staging", "production", "test"] = "local"

    # Database
    database_url: str = "postgresql+psycopg://USER:PASSWORD@localhost:5432/kua_kidijitali"
    db_echo: bool = False

    # Security & sessions
    # No hard-coded default: an unset SECRET_KEY gets a random per-process value (local/test only;
    # tokens then stop validating on restart). Staging/production must set it explicitly.
    secret_key: str = Field(default_factory=lambda: secrets.token_urlsafe(48))
    jwt_algorithm: str = "HS256"
    access_token_expire_seconds: int = 900  # 15 minutes
    refresh_token_expire_days: int = 30

    # Cookies & CSRF
    refresh_cookie_name: str = "kk_refresh_token"
    csrf_cookie_name: str = "kk_csrf_token"
    csrf_header_name: str = "X-CSRF-Token"
    cookie_secure: bool = True
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    cookie_domain: str | None = None

    # Rate limiting (auth endpoints)
    auth_rate_limit_per_minute: int = 20

    # CORS (comma-separated string or list; wildcard '*' is forbidden)
    cors_origins: str = "http://localhost:3000"

    # Provider settings (adapters)
    snippe_api_key: str = ""
    snippe_webhook_secret: str = ""
    snippe_base_url: str = "https://api.snippe.sh"
    snippe_timeout_seconds: float = 15.0
    # Where Snippe's hosted checkout sends the learner afterwards (https only). Arriving there
    # never unlocks anything; access comes only from a verified webhook or reconciliation.
    payment_redirect_url: str | None = None
    payment_session_expires_seconds: int = 3600
    snippe_webhook_tolerance_seconds: int = 300
    # AI tutor / KUA AI (MEMORY D4): openrouter (open-source models) or anthropic (Claude + Voyage).
    # Empty keys = AI unavailable (503).
    ai_provider: Literal["openrouter", "anthropic"] = "openrouter"
    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_model: str = "google/gemma-4-31b-it:free"
    # Tried once when the main model is retired, rate-limited or down. OpenRouter's free models
    # come and go; "openrouter/free" routes to whichever free model is available. Empty disables.
    openrouter_fallback_model: str = "openrouter/free"
    openrouter_embedding_model: str = "baai/bge-m3"
    openrouter_site_url: str = "http://localhost:3000"
    openrouter_app_name: str = "Kua Kidijitali (KUA AI)"
    anthropic_api_key: str = ""
    ai_model: str = "claude-opus-5-5"
    ai_effort: Literal["low", "medium", "high"] = "medium"
    voyage_api_key: str = ""
    voyage_base_url: str = "https://api.voyageai.com"
    embedding_model: str = "voyage-4"
    ai_top_k: int = 6
    ai_min_similarity: float = 0.3
    # Analytics (MEMORY D7): a learner is active after a learning action in this many days.
    active_learner_days: int = 30
    storage_bucket: str = ""

    # File storage (BE-04). "local" keeps private objects on disk and serves them only through
    # signed, short-lived API links. "vercel_blob" keeps them in a Vercel Blob store instead
    # (needed on Vercel, where the function disk is not persistent) and serves them through the
    # same signed links (MEMORY D13). It reads BLOB_READ_WRITE_TOKEN from the environment.
    # "s3" keeps them in an S3-compatible bucket (Neon Object Storage), again behind the same
    # signed links, using STORAGE_BUCKET and the STORAGE_S3_* settings below.
    storage_backend: Literal["local", "vercel_blob", "s3"] = "local"
    # Deliberately not the AWS_* names: the SDK would otherwise sign any real AWS call with them.
    storage_s3_endpoint_url: str = ""
    storage_s3_region: str = ""
    storage_s3_access_key_id: str = ""
    storage_s3_secret_access_key: str = ""
    local_storage_dir: str = "var/storage"
    # Must match the access mode the Blob store was created with. Keep it private: the store
    # holds learner submissions and paid resources.
    blob_access: Literal["private", "public"] = "private"
    # Scratch copy of objects being uploaded or served; safe to lose at any time.
    blob_cache_dir: str = "/tmp/kk-blob-cache"
    public_api_base_url: str = "http://localhost:8000"
    file_url_expire_seconds: int = 300
    max_thumbnail_bytes: int = 5 * 1024 * 1024
    max_resource_bytes: int = 50 * 1024 * 1024
    max_submission_bytes: int = 25 * 1024 * 1024

    @field_validator("database_url")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        if value.startswith("postgresql://"):
            return value.replace("postgresql://", "postgresql+psycopg://", 1)
        if value.startswith("postgres://"):
            return value.replace("postgres://", "postgresql+psycopg://", 1)
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        origins = [
            origin.strip().rstrip("/") for origin in self.cors_origins.split(",") if origin.strip()
        ]
        for origin in origins:
            if origin == "*":
                raise ValueError(
                    "Wildcard '*' is forbidden in CORS_ORIGINS when credentials are enabled."
                )
        return origins

    @model_validator(mode="after")
    def validate_production_invariants(self) -> Settings:
        # Validate CORS origins eagerly
        _ = self.cors_origin_list
        if "secret_key" in self.model_fields_set and len(self.secret_key) < 32:
            raise ValueError(
                "SECRET_KEY must be at least 32 characters when set (leave it unset locally)."
            )
        if self.storage_backend == "s3":
            missing = [
                name.upper()
                for name in (
                    "storage_bucket",
                    "storage_s3_endpoint_url",
                    "storage_s3_region",
                    "storage_s3_access_key_id",
                    "storage_s3_secret_access_key",
                )
                if not getattr(self, name)
            ]
            if missing:
                raise ValueError(f"STORAGE_BACKEND=s3 also needs: {', '.join(missing)}.")
        if self.environment in ("staging", "production"):
            if not self.cookie_secure:
                raise ValueError("COOKIE_SECURE must be true in staging and production.")
            if "secret_key" not in self.model_fields_set:
                raise ValueError("SECRET_KEY must be set explicitly in staging/production.")
            if len(self.secret_key) < 32 or self.secret_key.startswith(("change-me", "local-dev")):
                raise ValueError(
                    "SECRET_KEY must be a strong secret (>= 32 chars) in staging/production."
                )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
