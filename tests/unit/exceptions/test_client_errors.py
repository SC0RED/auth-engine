"""Tests for client error exceptions (HTTP 4xx)."""

from http import HTTPStatus

from src.exceptions import (
    AuthenticationError,
    AuthorizationError,
    BadRequestError,
    ClientError,
    ConflictError,
    NotFoundError,
    RateLimitError,
    ValidationError,
)


class TestClientErrors:
    """Tests for client error exceptions (4xx)."""

    def test_client_error_base(self) -> None:
        """Test ClientError base class."""
        error = ClientError("Client error occurred")

        assert error.http_status == HTTPStatus.BAD_REQUEST
        assert error.error_code == "CLIENT_ERROR"

    def test_validation_error_basic(self) -> None:
        """Test ValidationError with basic message."""
        error = ValidationError("Invalid input")

        assert error.http_status == HTTPStatus.BAD_REQUEST
        assert error.error_code == "VALIDATION_ERROR"
        assert error.message == "Invalid input"

    def test_validation_error_with_field_info(self) -> None:
        """Test ValidationError with field and value."""
        error = ValidationError(
            "Invalid email format",
            field="email",
            value="not-an-email",
        )

        assert error.context["field"] == "email"
        assert error.context["value"] == "not-an-email"

    def test_validation_error_with_field_and_context(self) -> None:
        """Test ValidationError combines field info with context."""
        error = ValidationError(
            "Invalid format",
            field="email",
            context={"extra": "info"},
        )

        assert error.context["field"] == "email"
        assert error.context["extra"] == "info"

    def test_not_found_error_basic(self) -> None:
        """Test NotFoundError with basic message."""
        error = NotFoundError("Resource not found")

        assert error.http_status == HTTPStatus.NOT_FOUND
        assert error.error_code == "NOT_FOUND"

    def test_not_found_error_with_resource_info(self) -> None:
        """Test NotFoundError with resource details."""
        error = NotFoundError(
            "User not found",
            resource_type="User",
            resource_id="user_123",
        )

        assert error.context["resource_type"] == "User"
        assert error.context["resource_id"] == "user_123"

    def test_conflict_error(self) -> None:
        """Test ConflictError."""
        error = ConflictError("Duplicate entry")

        assert error.http_status == HTTPStatus.CONFLICT
        assert error.error_code == "CONFLICT"

    def test_authentication_error(self) -> None:
        """Test AuthenticationError."""
        error = AuthenticationError("Invalid token")

        assert error.http_status == HTTPStatus.UNAUTHORIZED
        assert error.error_code == "AUTHENTICATION_FAILED"

    def test_authorization_error(self) -> None:
        """Test AuthorizationError."""
        error = AuthorizationError("Insufficient permissions")

        assert error.http_status == HTTPStatus.FORBIDDEN
        assert error.error_code == "AUTHORIZATION_FAILED"

    def test_rate_limit_error(self) -> None:
        """Test RateLimitError."""
        error = RateLimitError(
            "Too many requests",
            context={"retry_after_seconds": 60},
        )

        assert error.http_status == HTTPStatus.TOO_MANY_REQUESTS
        assert error.error_code == "RATE_LIMIT_EXCEEDED"
        assert error.context["retry_after_seconds"] == 60

    def test_bad_request_error(self) -> None:
        """Test BadRequestError."""
        error = BadRequestError("Malformed JSON")

        assert error.http_status == HTTPStatus.BAD_REQUEST
        assert error.error_code == "BAD_REQUEST"
