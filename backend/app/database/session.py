from __future__ import annotations

import asyncio
import sys
from collections.abc import AsyncGenerator
from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def engine_kwargs_for(database_url: str) -> dict[str, Any]:
    """Driver-specific engine options shared by the app and the test suite.

    PostgreSQL sessions are pinned to UTC so `timestamptz` values come back in UTC (the API
    contract requires UTC timestamps) and any server-side date bucketing uses UTC days.
    """
    if database_url.startswith("postgresql+psycopg"):
        if "-pooler." in database_url:
            return {"connect_args": {"prepare_threshold": None}}
        return {"connect_args": {"options": "-c timezone=UTC"}}
    return {}


def ensure_compatible_event_loop(database_url: str) -> None:
    """Fail fast when psycopg's async mode cannot run on the current event loop.

    On Windows the default asyncio loop is the ProactorEventLoop, which psycopg async does not
    support; every database call would otherwise fail with a 500 at request time.
    """
    if sys.platform != "win32" or not database_url.startswith("postgresql+psycopg"):
        return
    loop = asyncio.get_running_loop()
    proactor_cls = getattr(asyncio, "ProactorEventLoop", None)
    if proactor_cls is not None and isinstance(loop, proactor_cls):
        raise RuntimeError(
            "psycopg async mode cannot use the Windows ProactorEventLoop. Start the server with "
            "`uvicorn app.main:app --loop asyncio:SelectorEventLoop` (see README.md)."
        )


def get_engine() -> AsyncEngine:
    global _engine
    if _engine is None:
        settings = get_settings()
        pool_kwargs: dict[str, Any] = {}
        if settings.database_url.startswith("postgresql+psycopg"):
            # Recycle idle SSL connections before Neon's proxy / NAT closes them.
            pool_kwargs["pool_recycle"] = 300
        _engine = create_async_engine(
            settings.database_url,
            echo=settings.db_echo,
            pool_pre_ping=True,
            **pool_kwargs,
            **engine_kwargs_for(settings.database_url),
        )
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(
            bind=get_engine(),
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )
    return _session_factory


async def dispose_engine() -> None:
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
    _engine = None
    _session_factory = None


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Yield an AsyncSession with explicit transaction commit/rollback semantics.

    Always depend on it through `DbSession` (function scope), never `Depends(get_db)` directly.
    """
    session_factory = get_session_factory()
    async with session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


# `scope="function"` makes the commit run *before* the response is sent. With FastAPI's default
# ("request") scope the exit code runs after the response, so a failed commit would still return
# a 2xx to the client for data that was rolled back.
DbSession = Annotated[AsyncSession, Depends(get_db, scope="function")]
