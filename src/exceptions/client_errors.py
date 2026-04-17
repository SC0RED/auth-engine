"""Client error exceptions (HTTP 4xx).

These exceptions represent errors caused by the client:
- Invalid input data
- Missing or malformed requests
- Authentication/authorization failures
- Resource not found or conflicts

Usage:
    from src.exceptions import ValidationError, NotFoundError

    def get_user(user_id: str) -> User:
        user = repository.get(user_id)
        if user is None:
            raise NotFoundError(
                f"User {user_id} not found",
                context={"user_id": user_id},
            )
        return user
"""

from http import HTTPStatus
from typing import Any, ClassVar

from src.exceptions.base import AppError


class ClientError(AppError):
    """Base class for all client errors (4xx).

    Use this as a catch-all for client-side errors when you need
    to distinguish from server errors.
    """

    error_code: str = "CLIENT_ERROR"
    http_status: ClassVar[int] = HTTPStatus.BAD_REQUEST


class ValidationError(ClientError):
    """Input validation failed.

    Raise when request data fails validation rules.

    Example:
        >>> raise ValidationError(
        ...     "Invalid email format",
        ...     context={"field": "email", "value": "not-an-email"},
        ... )
    """

    error_code: str = "VALIDATION_ERROR"
    http_status: ClassVar[int] = HTTPStatus.BAD_REQUEST

    def __init__(
        self,
        message: str,
        *,
        field: str | None = None,
        value: Any = None,
        error_code: str | None = None,
        context: dict[str, Any] | None = None,
    ) -> None:
        """Initialize validation error with optional field info.

        Args:
            message: Description of the validation failure.
            field: Name of the field that failed validation.
            value: The invalid value (be careful with sensitive data).
            error_code: Override the class-level error_code for this instance.
            context: Additional context information.
        """
        context_dict = context or {}
        if field is not None:
            context_dict["field"] = field
        if value is not None:
            context_dict["value"] = value
        super().__init__(message, error_code=error_code, context=context_dict)


class NotFoundError(ClientError):
    """Requested resource not found.

    Raise when a specific resource cannot be located.

    Example:
        >>> raise NotFoundError(
        ...     "Signal not found",
        ...     resource_type="Signal",
        ...     resource_id="sig_123",
        ... )
    """

    error_code: str = "NOT_FOUND"
    http_status: ClassVar[int] = HTTPStatus.NOT_FOUND

    def __init__(
        self,
        message: str,
        *,
        resource_type: str | None = None,
        resource_id: str | None = None,
        error_code: str | None = None,
        context: dict[str, Any] | None = None,
    ) -> None:
        """Initialize not found error with optional resource info.

        Args:
            message: Description of what was not found.
            resource_type: Type of resource (e.g., "User", "Signal").
            resource_id: ID of the resource that was not found.
            error_code: Override the class-level error_code for this instance.
            context: Additional context information.
        """
        context_dict = context or {}
        if resource_type is not None:
            context_dict["resource_type"] = resource_type
        if resource_id is not None:
            context_dict["resource_id"] = resource_id
        super().__init__(message, error_code=error_code, context=context_dict)


class ConflictError(ClientError):
    """Resource state conflict.

    Raise when an operation conflicts with current state:
    - Duplicate resources
    - Concurrent modification
    - State machine violations

    Example:
        >>> raise ConflictError(
        ...     "User with this email already exists",
        ...     context={"email": "user@example.com"},
        ... )
    """

    error_code: str = "CONFLICT"
    http_status: ClassVar[int] = HTTPStatus.CONFLICT


class AuthenticationError(ClientError):
    """Authentication failed.

    Raise when authentication credentials are missing or invalid.
    Do NOT include sensitive details in the message or context.

    Example:
        >>> raise AuthenticationError("Invalid or expired token")
    """

    error_code: str = "AUTHENTICATION_FAILED"
    http_status: ClassVar[int] = HTTPStatus.UNAUTHORIZED


class AuthorizationError(ClientError):
    """Authorization failed.

    Raise when a user is authenticated but lacks permission.
    The user is known, but not allowed to perform the action.

    Example:
        >>> raise AuthorizationError(
        ...     "Insufficient permissions to delete resource",
        ...     context={"required_permission": "admin:delete"},
        ... )
    """

    error_code: str = "AUTHORIZATION_FAILED"
    http_status: ClassVar[int] = HTTPStatus.FORBIDDEN


class RateLimitError(ClientError):
    """Rate limit exceeded.

    Raise when a client has exceeded their request quota.

    Example:
        >>> raise RateLimitError(
        ...     "Rate limit exceeded",
        ...     context={"retry_after_seconds": 60},
        ... )
    """

    error_code: str = "RATE_LIMIT_EXCEEDED"
    http_status: ClassVar[int] = HTTPStatus.TOO_MANY_REQUESTS


class BadRequestError(ClientError):
    """Generic bad request.

    Use for malformed requests that don't fit other categories.
    Prefer more specific exceptions when possible.

    Example:
        >>> raise BadRequestError("Malformed JSON in request body")
    """

    error_code: str = "BAD_REQUEST"
    http_status: ClassVar[int] = HTTPStatus.BAD_REQUEST
