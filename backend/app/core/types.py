from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated

from pydantic import AfterValidator


def _to_utc(value: datetime) -> datetime:
    """Normalize to an aware UTC datetime (naive values are treated as UTC)."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


# Use for every timestamp in an API DTO: the shared contract requires ISO 8601 UTC timestamps,
# regardless of the database session timezone or driver (e.g. SQLite returns naive datetimes).
UTCDateTime = Annotated[datetime, AfterValidator(_to_utc)]


def _strip_non_blank(value: str) -> str:
    stripped = value.strip()
    if not stripped:
        raise ValueError("Must not be blank.")
    return stripped


# Trimmed text that must not be empty or whitespace-only (titles, names).
NonBlankStr = Annotated[str, AfterValidator(_strip_non_blank)]
