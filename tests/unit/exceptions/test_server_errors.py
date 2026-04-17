"""Tests for server error exceptions (HTTP 5xx)."""

from http import HTTPStatus

from src.exceptions import (
    ConfigurationError,
    DatabaseError,
    ExternalServiceError,
    ProcessingError,
    ServerError,
    ServiceUnavailableError,
    TimeoutError,
)


class TestServerErrors:
    """Tests for server error exceptions (5xx)."""

    def test_server_error_base(self) -> None:
        """Test ServerError base class."""
        error = ServerError("Server error occurred")

        assert error.http_status == HTTPStatus.INTERNAL_SERVER_ERROR
        assert error.error_code == "SERVER_ERROR"

    def test_processing_error(self) -> None:
        """Test ProcessingError."""
        error = ProcessingError("Failed to calculate")

        assert error.http_status == HTTPStatus.INTERNAL_SERVER_ERROR
        assert error.error_code == "PROCESSING_ERROR"

    def test_external_service_error_basic(self) -> None:
        """Test ExternalServiceError with basic message."""
        error = ExternalServiceError("API call failed")

        assert error.http_status == HTTPStatus.BAD_GATEWAY
        assert error.error_code == "EXTERNAL_SERVICE_ERROR"

    def test_external_service_error_with_service_name(self) -> None:
        """Test ExternalServiceError with service name."""
        error = ExternalServiceError(
            "Payment failed",
            service_name="stripe",
        )

        assert error.context["service_name"] == "stripe"

    def test_database_error(self) -> None:
        """Test DatabaseError."""
        error = DatabaseError("Connection failed")

        assert error.http_status == HTTPStatus.INTERNAL_SERVER_ERROR
        assert error.error_code == "DATABASE_ERROR"

    def test_configuration_error(self) -> None:
        """Test ConfigurationError."""
        error = ConfigurationError("Missing DATABASE_URL")

        assert error.http_status == HTTPStatus.INTERNAL_SERVER_ERROR
        assert error.error_code == "CONFIGURATION_ERROR"

    def test_service_unavailable_error(self) -> None:
        """Test ServiceUnavailableError."""
        error = ServiceUnavailableError("Under maintenance")

        assert error.http_status == HTTPStatus.SERVICE_UNAVAILABLE
        assert error.error_code == "SERVICE_UNAVAILABLE"

    def test_timeout_error(self) -> None:
        """Test TimeoutError."""
        error = TimeoutError("Query timed out")

        assert error.http_status == HTTPStatus.GATEWAY_TIMEOUT
        assert error.error_code == "TIMEOUT"
