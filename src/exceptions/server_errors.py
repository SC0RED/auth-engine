"""Server error exceptions (HTTP 5xx).

These exceptions represent errors caused by the server:
- Internal processing failures
- External service failures
- Database errors
- Configuration errors

Usage:
    from src.exceptions import DatabaseError, ExternalServiceError

    def save_user(user: User) -> None:
        try:
            database.save(user)
        except DatabaseConnectionError as e:
            raise DatabaseError(
                "Failed to save user",
                context={"user_id": user.id, "operation": "save"},
            ) from e
"""

from http import HTTPStatus
from typing import Any, ClassVar

from src.exceptions.base import AppError


class ServerError(AppError):
    """Base class for all server errors (5xx).

    Use this as a catch-all for server-side errors when you need
    to distinguish from client errors.
    """

    error_code: str = "SERVER_ERROR"
    http_status: ClassVar[int] = HTTPStatus.INTERNAL_SERVER_ERROR


class ProcessingError(ServerError):
    """Business logic processing failed.

    Raise when internal processing fails due to an unexpected condition.
    This is for errors in your own code, not external dependencies.

    Example:
        >>> raise ProcessingError(
        ...     "Failed to calculate risk score",
        ...     context={"signal_id": "sig_123", "step": "aggregation"},
        ... )
    """

    error_code: str = "PROCESSING_ERROR"
    http_status: ClassVar[int] = HTTPStatus.INTERNAL_SERVER_ERROR


class ExternalServiceError(ServerError):
    """External service call failed.

    Raise when a call to an external service (API, third-party) fails.
    Include the service name for debugging.

    Example:
        >>> raise ExternalServiceError(
        ...     "Payment provider unavailable",
        ...     service_name="stripe",
        ...     context={"operation": "charge", "timeout": True},
        ... )
    """

    error_code: str = "EXTERNAL_SERVICE_ERROR"
    http_status: ClassVar[int] = HTTPStatus.BAD_GATEWAY

    def __init__(
        self,
        message: str,
        *,
        service_name: str | None = None,
        context: dict[str, Any] | None = None,
    ) -> None:
        """Initialize external service error.

        Args:
            message: Description of the failure.
            service_name: Name of the external service that failed.
            context: Additional context information.
        """
        context_dict = context or {}
        if service_name is not None:
            context_dict["service_name"] = service_name
        super().__init__(message, context=context_dict)


class DatabaseError(ServerError):
    """Database operation failed.

    Raise when a database operation fails (connection, query, transaction).

    Example:
        >>> raise DatabaseError(
        ...     "Failed to execute query",
        ...     context={"table": "signals", "operation": "insert"},
        ... )
    """

    error_code: str = "DATABASE_ERROR"
    http_status: ClassVar[int] = HTTPStatus.INTERNAL_SERVER_ERROR


class ConfigurationError(ServerError):
    """Configuration is invalid or missing.

    Raise when required configuration is missing or invalid.
    This typically indicates a deployment or setup issue.

    Example:
        >>> raise ConfigurationError(
        ...     "Missing required environment variable",
        ...     context={"variable": "DATABASE_URL"},
        ... )
    """

    error_code: str = "CONFIGURATION_ERROR"
    http_status: ClassVar[int] = HTTPStatus.INTERNAL_SERVER_ERROR


class ServiceUnavailableError(ServerError):
    """Service temporarily unavailable.

    Raise when the service cannot handle requests temporarily:
    - Maintenance mode
    - Overloaded
    - Dependency unavailable

    Example:
        >>> raise ServiceUnavailableError(
        ...     "Service is under maintenance",
        ...     context={"retry_after_seconds": 300},
        ... )
    """

    error_code: str = "SERVICE_UNAVAILABLE"
    http_status: ClassVar[int] = HTTPStatus.SERVICE_UNAVAILABLE


class TimeoutError(ServerError):
    """Operation timed out.

    Raise when an operation exceeds its time limit.

    Example:
        >>> raise TimeoutError(
        ...     "Query execution timed out",
        ...     context={"timeout_seconds": 30, "operation": "aggregate"},
        ... )
    """

    error_code: str = "TIMEOUT"
    http_status: ClassVar[int] = HTTPStatus.GATEWAY_TIMEOUT
