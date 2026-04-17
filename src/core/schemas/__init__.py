"""Shared Pydantic schemas for API responses and pagination."""

from src.core.schemas.envelope import ErrorDetail, ErrorResponse, ResponseMeta, SuccessResponse
from src.core.schemas.pagination import PaginationMeta, PaginationParams

__all__ = [
    "ErrorDetail",
    "ErrorResponse",
    "PaginationMeta",
    "PaginationParams",
    "ResponseMeta",
    "SuccessResponse",
]
