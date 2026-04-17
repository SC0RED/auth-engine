"""Base exception classes for the application.

This module provides the foundation for the exception hierarchy using:
- Template Method Pattern: Base class defines structure, subclasses customize
- Registry Pattern: Auto-registration for error code lookup

Design Principles:
- Exceptions are specific and informative (fail-fast)
- All exceptions inherit from AppError for unified handling
- Each exception carries error_code, http_status, and context
- Structured output for API responses and logging
"""

from http import HTTPStatus
from typing import Any, ClassVar


class AppError(Exception):
    """Base exception for all application errors.

    All custom exceptions inherit from this class, enabling:
    - Single catch block for all application errors
    - Consistent error response structure
    - Automatic HTTP status code mapping

    Attributes:
        message: Human-readable error description.
        error_code: Machine-readable error code (e.g., "VALIDATION_ERROR").
        http_status: HTTP status code for API responses.
        context: Additional debugging information.

    Example:
        >>> raise AppError("Something went wrong", context={"id": "123"})
    """

    error_code: str = "INTERNAL_ERROR"
    http_status: ClassVar[int] = HTTPStatus.INTERNAL_SERVER_ERROR

    # Registry of all exception classes by error_code
    _registry: ClassVar[dict[str, type["AppError"]]] = {}

    def __init_subclass__(cls, **kwargs: Any) -> None:
        """Register subclass in the exception registry."""
        super().__init_subclass__(**kwargs)
        # Register by error_code for reverse lookup
        cls._registry[cls.error_code] = cls

    def __init__(
        self,
        message: str,
        *,
        error_code: str | None = None,
        context: dict[str, Any] | None = None,
    ) -> None:
        """Initialize the exception.

        Args:
            message: Human-readable error description.
            error_code: Override the class-level error_code for this instance.
            context: Additional key-value pairs for debugging.
        """
        super().__init__(message)
        self.message = message
        if error_code is not None:
            self.error_code = error_code
        self.context = context or {}

    def to_dict(self) -> dict[str, Any]:
        """Convert exception to dictionary for API responses.

        Returns:
            Dictionary with error details suitable for JSON serialization.
        """
        return {
            "error_code": self.error_code,
            "message": self.message,
            "context": self.context,
        }

    def to_log_dict(self) -> dict[str, Any]:
        """Convert exception to dictionary for structured logging.

        Returns:
            Dictionary with full error details for logging.
        """
        return {
            "error_code": self.error_code,
            "http_status": self.http_status,
            "message": self.message,
            "context": self.context,
            "exception_type": self.__class__.__name__,
        }

    @classmethod
    def get_by_error_code(cls, error_code: str) -> type["AppError"] | None:
        """Look up exception class by error code.

        Args:
            error_code: The error code to look up.

        Returns:
            The exception class, or None if not found.
        """
        return cls._registry.get(error_code)

    def __str__(self) -> str:
        """Return string representation."""
        if self.context:
            return f"{self.message} (context: {self.context})"
        return self.message

    def __repr__(self) -> str:
        """Return detailed representation."""
        return (
            f"{self.__class__.__name__}("
            f"message={self.message!r}, "
            f"error_code={self.error_code!r}, "
            f"context={self.context!r})"
        )
