"""Standard API response envelope schemas.

All API endpoints return responses wrapped in these envelopes for
consistent structure across the platform.

Success response format:
    {
        "data": { ... },
        "meta": { "request_id": "...", "timestamp": "..." }
    }

Error response format (RFC 7807 Problem Details):
    {
        "error": {
            "code": "VALIDATION_ERROR",
            "message": "Email is required",
            "details": [{"field": "email", "message": "This field is required"}]
        },
        "meta": { "request_id": "...", "timestamp": "..." }
    }
"""

from datetime import UTC, datetime
from typing import Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class ResponseMeta(BaseModel):
    """Metadata included in every API response.

    Attributes:
        request_id: Unique identifier for request tracing.
        timestamp: ISO 8601 timestamp of the response.
    """

    request_id: str | None = Field(default=None)
    timestamp: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())


class SuccessResponse(BaseModel, Generic[T]):
    """Standard success response envelope.

    Wraps the response data with metadata for consistency.

    Attributes:
        data: The response payload.
        meta: Response metadata (request_id, timestamp).
    """

    data: T
    meta: ResponseMeta = Field(default_factory=ResponseMeta)


class ErrorDetail(BaseModel):
    """Single validation error detail.

    Attributes:
        field: The field that failed validation.
        message: Human-readable error message for this field.
    """

    field: str
    message: str


class ErrorBody(BaseModel):
    """Error information in the response.

    Attributes:
        code: Machine-readable error code (e.g., "VALIDATION_ERROR").
        message: Human-readable error description.
        details: Optional list of field-level errors.
    """

    code: str
    message: str
    details: list[ErrorDetail] = []


class ErrorResponse(BaseModel):
    """Standard error response envelope.

    Follows RFC 7807 Problem Details structure.

    Attributes:
        error: The error information.
        meta: Response metadata (request_id, timestamp).
    """

    error: ErrorBody
    meta: ResponseMeta = Field(default_factory=ResponseMeta)


def create_response[T](data: T) -> dict[str, object]:  # pyright: ignore[reportInvalidTypeVarUse]
    """Create a standard success response envelope.

    Args:
        data: The response payload (any Pydantic-serializable type).

    Returns:
        Dictionary with data and meta keys.
    """
    return SuccessResponse[T](data=data).model_dump()
