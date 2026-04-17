"""Shared utilities for user management API routes.

Common helper functions for building API responses.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from src.core.schemas.envelope import create_response
from src.core.schemas.pagination import PaginationMeta


def build_paginated_response(
    items: list[Any],
    response_model: type[BaseModel],
    page: int,
    page_size: int,
    total_count: int,
) -> dict[str, object]:
    """Build paginated list response with items and pagination metadata.

    Args:
        items: List of model instances to serialize
        response_model: Pydantic model for serializing items
        page: Current page number
        page_size: Number of items per page
        total_count: Total number of items

    Returns:
        API response dict with items and pagination
    """
    return create_response(
        {
            "items": [response_model.model_validate(item).model_dump() for item in items],
            "pagination": PaginationMeta(
                page=page,
                page_size=page_size,
                total_count=total_count,
            ).model_dump(),
        }
    )
