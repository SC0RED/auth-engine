"""Tests for the base AppError class and inheritance hierarchy."""

from http import HTTPStatus

from src.exceptions import (
    AuthenticationError,
    AuthorizationError,
    BadRequestError,
    ClientError,
    ConfigurationError,
    ConflictError,
    DatabaseError,
    ExternalServiceError,
    NotFoundError,
    ProcessingError,
    RateLimitError,
    ServerError,
    ServiceUnavailableError,
    AppError,
    TimeoutError,
    ValidationError,
)


class TestAppError:
    """Tests for the base AppError class."""

    def test_create_with_message_only(self) -> None:
        """Test creating exception with just a message."""
        error = AppError("Something went wrong")

        assert error.message == "Something went wrong"
        assert error.error_code == "INTERNAL_ERROR"
        assert error.http_status == HTTPStatus.INTERNAL_SERVER_ERROR
        assert error.context == {}

    def test_create_with_context(self) -> None:
        """Test creating exception with context."""
        error = AppError(
            "Failed to process",
            context={"user_id": "123", "action": "save"},
        )

        assert error.context == {"user_id": "123", "action": "save"}

    def test_to_dict_returns_structured_data(self) -> None:
        """Test to_dict returns proper structure."""
        error = AppError(
            "Test error",
            context={"key": "value"},
        )

        result = error.to_dict()

        assert result == {
            "error_code": "INTERNAL_ERROR",
            "message": "Test error",
            "context": {"key": "value"},
        }

    def test_to_log_dict_includes_all_fields(self) -> None:
        """Test to_log_dict includes all fields for logging."""
        error = AppError("Test error")

        result = error.to_log_dict()

        assert result["error_code"] == "INTERNAL_ERROR"
        assert result["http_status"] == HTTPStatus.INTERNAL_SERVER_ERROR
        assert result["message"] == "Test error"
        assert result["exception_type"] == "AppError"

    def test_str_without_context(self) -> None:
        """Test string representation without context."""
        error = AppError("Test error")

        assert str(error) == "Test error"

    def test_str_with_context(self) -> None:
        """Test string representation with context."""
        error = AppError("Test error", context={"id": "123"})

        assert "Test error" in str(error)
        assert "context" in str(error)
        assert "id" in str(error)

    def test_repr(self) -> None:
        """Test repr representation."""
        error = AppError("Test error", context={"id": "123"})

        repr_str = repr(error)

        assert "AppError" in repr_str
        assert "Test error" in repr_str
        assert "INTERNAL_ERROR" in repr_str

    def test_registry_contains_subclasses(self) -> None:
        """Test that all subclasses are registered via get_by_error_code."""
        # Use public method to verify registration
        assert AppError.get_by_error_code("VALIDATION_ERROR") is not None
        assert AppError.get_by_error_code("NOT_FOUND") is not None
        assert AppError.get_by_error_code("DATABASE_ERROR") is not None

    def test_get_by_error_code_returns_class(self) -> None:
        """Test looking up exception class by error code."""
        result = AppError.get_by_error_code("VALIDATION_ERROR")

        assert result is ValidationError

    def test_get_by_error_code_returns_none_for_unknown(self) -> None:
        """Test looking up unknown error code returns None."""
        result = AppError.get_by_error_code("UNKNOWN_CODE")

        assert result is None


class TestExceptionInheritance:
    """Tests for exception inheritance hierarchy."""

    def test_all_client_errors_are_app_errors(self) -> None:
        """Test all client errors inherit from AppError."""
        client_errors = [
            ValidationError("test"),
            NotFoundError("test"),
            ConflictError("test"),
            AuthenticationError("test"),
            AuthorizationError("test"),
            RateLimitError("test"),
            BadRequestError("test"),
        ]

        for error in client_errors:
            assert isinstance(error, AppError)
            assert isinstance(error, ClientError)

    def test_all_server_errors_are_app_errors(self) -> None:
        """Test all server errors inherit from AppError."""
        server_errors = [
            ProcessingError("test"),
            DatabaseError("test"),
            ConfigurationError("test"),
            ExternalServiceError("test"),
            ServiceUnavailableError("test"),
            TimeoutError("test"),
        ]

        for error in server_errors:
            assert isinstance(error, AppError)
            assert isinstance(error, ServerError)

    def test_can_catch_all_with_base_exception(self) -> None:
        """Test catching all exceptions with AppError."""
        exceptions_to_test = [
            ValidationError("test"),
            NotFoundError("test"),
            DatabaseError("test"),
            ExternalServiceError("test"),
        ]

        for exc in exceptions_to_test:
            try:
                raise exc
            except AppError as caught:
                assert caught is exc
