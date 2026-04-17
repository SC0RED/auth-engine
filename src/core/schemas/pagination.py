"""Pagination schemas for list endpoints.

Provides query parameter parsing and response metadata for paginated
list operations.

Usage:
    from src.core.schemas.pagination import PaginationParams, PaginationMeta

    @router.get("/users")
    async def list_users(
        pagination: PaginationParams = Depends(),
    ) -> SuccessResponse[list[UserResponse]]:
        ...
"""

from pydantic import BaseModel, Field


class PaginationParams(BaseModel):
    """Query parameters for paginated list endpoints.

    Attributes:
        page: Page number (1-indexed).
        page_size: Number of items per page.
    """

    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)

    @property
    def offset(self) -> int:
        """Calculate the SQL OFFSET from page and page_size."""
        return (self.page - 1) * self.page_size


class PaginationMeta(BaseModel):
    """Pagination metadata included in list responses.

    Attributes:
        page: Current page number.
        page_size: Items per page.
        total_count: Total number of items across all pages.
    """

    page: int
    page_size: int
    total_count: int
