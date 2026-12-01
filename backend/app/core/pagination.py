from __future__ import annotations

from collections.abc import Sequence
from typing import Annotated

from fastapi import Query
from pydantic import BaseModel, ConfigDict, Field


class PageParams(BaseModel):
    """Standard pagination query parameters (`page`, `page_size`)."""

    model_config = ConfigDict(extra="forbid")

    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


def get_page_params(
    page: Annotated[int, Query(ge=1, description="1-indexed page number")] = 1,
    page_size: Annotated[int, Query(ge=1, le=100, description="Items per page (max 100)")] = 20,
) -> PageParams:
    return PageParams(page=page, page_size=page_size)


class PaginatedResponse[T](BaseModel):
    """Shared list envelope (`{items, total, page, page_size}`)."""

    items: list[T]
    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)


def paginate[T](
    items: Sequence[T],
    *,
    total: int,
    params: PageParams,
) -> PaginatedResponse[T]:
    return PaginatedResponse[T](
        items=list(items),
        total=total,
        page=params.page,
        page_size=params.page_size,
    )
