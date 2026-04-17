"""Tests for exception handlers and response utilities."""

import json
from collections.abc import Iterator
from http import HTTPStatus
from unittest.mock import MagicMock

import pytest
from sqlalchemy.exc import IntegrityError

from src.core.exceptions.constraint_registry import clear_registry, register_constraint
from src.exceptions import (
    AuthenticationError,
    ConflictError,
    NotFoundError,
    RateLimitError,
    ValidationError,
    create_error_response,
    create_exception_handler,
    create_success_response,
    get_http_status_for_error_code,
)
from src.exceptions.handlers import convert_integrity_error, get_constraint_name


class TestErrorResponseCreation:
    """Tests for error response utilities."""

    def test_create_error_response_basic(self) -> None:
        """Test creating basic error response."""
        error = ValidationError("Invalid input")

        response = create_error_response(error)

        assert response["statusCode"] == HTTPStatus.BAD_REQUEST
        assert response["headers"]["Content-Type"] == "application/problem+json"

        body = json.loads(response["body"])
        assert body["type"] == "https://errors.example.com/VALIDATION_ERROR"
        assert body["title"] == "Validation Error"
        assert body["status"] == HTTPStatus.BAD_REQUEST
        assert body["detail"] == "Invalid input"

    def test_create_error_response_with_request_id(self) -> None:
        """Test error response includes request ID."""
        error = NotFoundError("Resource not found")

        response = create_error_response(error, request_id="req_123")

        body = json.loads(response["body"])
        assert body["instance"] == "/requests/req_123"

    def test_create_error_response_with_context(self) -> None:
        """Test error response includes context."""
        error = ValidationError("Invalid", context={"field": "email"})

        response = create_error_response(error, include_context=True)

        body = json.loads(response["body"])
        assert body["context"] == {"field": "email"}

    def test_create_error_response_without_context(self) -> None:
        """Test error response excludes context when disabled."""
        error = ValidationError("Invalid", context={"field": "email"})

        response = create_error_response(error, include_context=False)

        body = json.loads(response["body"])
        assert "context" not in body

    def test_create_success_response(self) -> None:
        """Test creating success response."""
        response = create_success_response(200, {"status": "ok"})

        assert response["statusCode"] == 200
        assert response["headers"]["Content-Type"] == "application/json"
        assert json.loads(response["body"]) == {"status": "ok"}


class TestExceptionHandler:
    """Tests for the create_exception_handler decorator."""

    def test_passes_through_successful_return(self) -> None:
        """Test decorator passes through successful returns."""

        @create_exception_handler
        def successful_handler(event: dict, context: object) -> dict:
            return {"statusCode": 200, "body": "success"}

        result = successful_handler({}, None)

        assert result == {"statusCode": 200, "body": "success"}

    def test_catches_app_error(self) -> None:
        """Test decorator catches AppError."""

        def generate_validation_error() -> None:
            raise ValidationError("Invalid input")

        @create_exception_handler
        def failing_handler(event: dict, context: object) -> dict:
            generate_validation_error()
            return {}

        result = failing_handler({}, None)

        assert result["statusCode"] == HTTPStatus.BAD_REQUEST
        body = json.loads(result["body"])
        assert body["detail"] == "Invalid input"

    def test_extracts_request_id_from_event(self) -> None:
        """Test decorator extracts request ID from Lambda event."""

        def generate_not_found_error() -> None:
            raise NotFoundError("Not found")

        @create_exception_handler
        def handler_with_request_id(event: dict, context: object) -> dict:
            generate_not_found_error()
            return {}

        event = {"requestContext": {"requestId": "test-req-123"}}
        result = handler_with_request_id(event, None)

        body = json.loads(result["body"])
        assert body["instance"] == "/requests/test-req-123"

    def test_does_not_catch_non_app_errors(self) -> None:
        """Test decorator does not catch other exceptions."""

        def generate_value_error() -> None:
            raise ValueError("Not a AppError")

        @create_exception_handler
        def handler_with_value_error(event: dict, context: object) -> dict:
            generate_value_error()
            return {}

        with pytest.raises(ValueError, match="Not a AppError"):
            handler_with_value_error({}, None)

    def test_handles_empty_args(self) -> None:
        """Test decorator handles handler called with no arguments."""

        def generate_validation_error() -> None:
            raise ValidationError("No args provided")

        @create_exception_handler
        def handler_no_args() -> dict:
            generate_validation_error()
            return {}

        result = handler_no_args()

        assert result["statusCode"] == HTTPStatus.BAD_REQUEST
        body = json.loads(result["body"])
        assert body["detail"] == "No args provided"
        # No instance field since no request_id could be extracted
        assert "instance" not in body

    def test_handles_non_dict_event(self) -> None:
        """Test decorator handles non-dict first argument."""

        def generate_not_found_error() -> None:
            raise NotFoundError("Resource missing")

        @create_exception_handler
        def handler_with_string_event(event: str, context: object) -> dict:
            generate_not_found_error()
            return {}

        # Pass a string instead of dict as first argument
        result = handler_with_string_event("not a dict", None)

        assert result["statusCode"] == HTTPStatus.NOT_FOUND
        body = json.loads(result["body"])
        assert body["detail"] == "Resource missing"
        assert "instance" not in body

    def test_handles_missing_request_context(self) -> None:
        """Test decorator handles event without requestContext."""

        def generate_conflict_error() -> None:
            raise ConflictError("Duplicate entry")

        @create_exception_handler
        def handler_no_request_context(event: dict, context: object) -> dict:
            generate_conflict_error()
            return {}

        # Event without requestContext
        result = handler_no_request_context({"body": "data"}, None)

        assert result["statusCode"] == HTTPStatus.CONFLICT
        body = json.loads(result["body"])
        assert "instance" not in body

    def test_handles_non_dict_request_context(self) -> None:
        """Test decorator handles non-dict requestContext."""

        def generate_auth_error() -> None:
            raise AuthenticationError("Invalid token")

        @create_exception_handler
        def handler_bad_request_context(event: dict, context: object) -> dict:
            generate_auth_error()
            return {}

        # requestContext is a string instead of dict
        event = {"requestContext": "not a dict"}
        result = handler_bad_request_context(event, None)

        assert result["statusCode"] == HTTPStatus.UNAUTHORIZED
        body = json.loads(result["body"])
        assert "instance" not in body

    def test_handles_non_string_request_id(self) -> None:
        """Test decorator handles non-string requestId in requestContext."""

        def generate_rate_limit_error() -> None:
            raise RateLimitError("Too many requests")

        @create_exception_handler
        def handler_numeric_request_id(event: dict, context: object) -> dict:
            generate_rate_limit_error()
            return {}

        # requestId is an integer instead of string
        event = {"requestContext": {"requestId": 12345}}
        result = handler_numeric_request_id(event, None)

        assert result["statusCode"] == HTTPStatus.TOO_MANY_REQUESTS
        body = json.loads(result["body"])
        # No instance because requestId is not a string
        assert "instance" not in body


class TestGetHttpStatusForErrorCode:
    """Tests for get_http_status_for_error_code function."""

    def test_returns_status_for_known_error_code(self) -> None:
        """Test returning status for known error codes."""
        assert get_http_status_for_error_code("VALIDATION_ERROR") == HTTPStatus.BAD_REQUEST
        assert get_http_status_for_error_code("NOT_FOUND") == HTTPStatus.NOT_FOUND
        assert get_http_status_for_error_code("DATABASE_ERROR") == HTTPStatus.INTERNAL_SERVER_ERROR

    def test_returns_500_for_unknown_error_code(self) -> None:
        """Test returning 500 for unknown error codes."""
        result = get_http_status_for_error_code("UNKNOWN_ERROR")

        assert result == HTTPStatus.INTERNAL_SERVER_ERROR


def _build_integrity_error(
    constraint_name: str | None = None,
    *,
    use_diag: bool = False,
) -> IntegrityError:
    """Build a mock IntegrityError with an optional constraint name.

    Args:
        constraint_name: The constraint name to embed in the error.
        use_diag: If True, put the constraint name in orig.diag (psycopg2 style).
    """
    original = MagicMock()
    if use_diag:
        original.constraint_name = None
        diagnostics = MagicMock()
        diagnostics.constraint_name = constraint_name
        original.diag = diagnostics
    else:
        original.constraint_name = constraint_name
    return IntegrityError(
        statement="INSERT INTO users ...",
        params={},
        orig=original,
    )


class TestExtractConstraintName:
    """Tests for the get_constraint_name function."""

    def test_extract_from_asyncpg_attribute(self) -> None:
        """Extract constraint name from asyncpg-style orig.constraint_name."""
        error = _build_integrity_error("uq_users_email")

        assert get_constraint_name(error) == "uq_users_email"

    def test_extract_from_psycopg2_diag(self) -> None:
        """Extract constraint name from psycopg2-style orig.diag.constraint_name."""
        error = _build_integrity_error("uq_roles_name_org", use_diag=True)

        assert get_constraint_name(error) == "uq_roles_name_org"

    def test_returns_none_when_orig_is_none(self) -> None:
        """Return None when the original exception is None."""
        error = IntegrityError(
            statement="INSERT INTO ...",
            params={},
            orig=None,
        )

        assert get_constraint_name(error) is None

    def test_returns_none_when_no_constraint_attribute(self) -> None:
        """Return None when orig has no constraint_name attribute."""
        original = MagicMock(spec=[])
        error = IntegrityError(
            statement="INSERT INTO ...",
            params={},
            orig=original,
        )

        assert get_constraint_name(error) is None


class TestMapIntegrityError:
    """Tests for the convert_integrity_error function."""

    @pytest.fixture(autouse=True)
    def _setup_registry(self) -> Iterator[None]:
        """Register test constraints for each test."""
        clear_registry()
        register_constraint(
            "uq_users_email",
            "USER_EMAIL_EXISTS",
            HTTPStatus.CONFLICT,
            "Email already registered",
        )
        yield
        clear_registry()

    def test_maps_known_constraint(self) -> None:
        """A known constraint name maps to the registered error code."""
        error = _build_integrity_error("uq_users_email")

        mapping = convert_integrity_error(error)

        assert mapping.error_code == "USER_EMAIL_EXISTS"
        assert mapping.http_status == HTTPStatus.CONFLICT
        assert mapping.message == "Email already registered"

    def test_maps_unknown_constraint_to_conflict(self) -> None:
        """An unknown constraint name falls back to generic CONFLICT."""
        error = _build_integrity_error("some_random_constraint")

        mapping = convert_integrity_error(error)

        assert mapping.error_code == "CONFLICT"
        assert mapping.http_status == HTTPStatus.CONFLICT

    def test_maps_none_constraint_to_conflict(self) -> None:
        """When constraint name cannot be extracted, returns CONFLICT."""
        error = IntegrityError(
            statement="INSERT INTO ...",
            params={},
            orig=None,
        )

        mapping = convert_integrity_error(error)

        assert mapping.error_code == "CONFLICT"
        assert mapping.http_status == HTTPStatus.CONFLICT


class TestExceptionHandlerWithIntegrityError:
    """Tests for create_exception_handler catching IntegrityError."""

    @pytest.fixture(autouse=True)
    def _setup_registry(self) -> Iterator[None]:
        """Register test constraints."""
        clear_registry()
        register_constraint(
            "uq_users_email",
            "USER_EMAIL_EXISTS",
            HTTPStatus.CONFLICT,
            "Email already registered",
        )
        yield
        clear_registry()

    def test_catches_integrity_error_with_known_constraint(self) -> None:
        """Decorator converts IntegrityError with known constraint to error response."""

        @create_exception_handler
        def handler_with_integrity_error(event: dict, context: object) -> dict:
            raise _build_integrity_error("uq_users_email")

        result = handler_with_integrity_error({}, None)

        assert result["statusCode"] == HTTPStatus.CONFLICT
        body = json.loads(result["body"])
        assert body["title"] == "User Email Exists"
        assert body["detail"] == "Email already registered"
        assert body["status"] == HTTPStatus.CONFLICT

    def test_catches_integrity_error_with_unknown_constraint(self) -> None:
        """Decorator converts IntegrityError with unknown constraint to CONFLICT."""

        @create_exception_handler
        def handler_with_unknown_constraint(event: dict, context: object) -> dict:
            raise _build_integrity_error("unknown_constraint")

        result = handler_with_unknown_constraint({}, None)

        assert result["statusCode"] == HTTPStatus.CONFLICT
        body = json.loads(result["body"])
        assert body["title"] == "Conflict"

    def test_integrity_error_includes_request_id(self) -> None:
        """IntegrityError response includes request_id when available."""

        @create_exception_handler
        def handler_with_request_id(event: dict, context: object) -> dict:
            raise _build_integrity_error("uq_users_email")

        event = {"requestContext": {"requestId": "req-456"}}
        result = handler_with_request_id(event, None)

        body = json.loads(result["body"])
        assert body["instance"] == "/requests/req-456"
