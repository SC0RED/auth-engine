"""Tests for Lambda logging adapter."""

from unittest.mock import MagicMock

import pytest

from src.logging import clear_context, get_correlation_id, get_extra_context
from src.logging.adapters.lambda_adapter import (
    get_trace_id_from_header,
    set_lambda_context,
    set_lambda_context_minimal,
)
from src.logging.logger import reset_logging


@pytest.fixture(autouse=True)
def reset_logging_state() -> None:
    """Reset logging state before each test."""
    reset_logging()
    clear_context()


class TestLambdaAdapter:
    """Tests for Lambda adapter."""

    def test_set_lambda_context_sets_correlation_id(self) -> None:
        """Test Lambda context sets correlation ID from aws_request_id."""

        event: dict[str, object] = {}
        context = MagicMock()
        context.aws_request_id = "lambda-request-123"
        context.function_name = "test-function"
        context.function_version = "$LATEST"

        set_lambda_context(event, context)

        assert get_correlation_id() == "lambda-request-123"

    def test_set_lambda_context_sets_function_metadata(self) -> None:
        """Test Lambda context sets function name and version."""

        event: dict[str, object] = {}
        context = MagicMock()
        context.aws_request_id = "req-123"
        context.function_name = "my-function"
        context.function_version = "v1"

        set_lambda_context(event, context)

        extra = get_extra_context()
        assert extra["function_name"] == "my-function"
        assert extra["function_version"] == "v1"

    def test_set_lambda_context_extracts_api_gateway_info(self) -> None:
        """Test Lambda context extracts API Gateway request info."""

        event: dict[str, object] = {
            "httpMethod": "GET",
            "path": "/users",
            "requestContext": {
                "requestId": "api-gw-req-123",
            },
        }
        context = MagicMock()
        context.aws_request_id = "req-123"
        context.function_name = "api-handler"
        context.function_version = "$LATEST"

        set_lambda_context(event, context)

        extra = get_extra_context()
        assert extra["http_method"] == "GET"
        assert extra["path"] == "/users"
        assert extra["api_request_id"] == "api-gw-req-123"


class TestLambdaAdapterMinimal:
    """Tests for Lambda adapter minimal function."""

    def test_set_lambda_context_minimal(self) -> None:
        """Test set_lambda_context_minimal sets basic context."""

        context = MagicMock()
        context.aws_request_id = "minimal-req-123"
        context.function_name = "minimal-func"
        context.function_version = "v2"

        set_lambda_context_minimal(context)

        assert get_correlation_id() == "minimal-req-123"
        extra = get_extra_context()
        assert extra["function_name"] == "minimal-func"
        assert extra["function_version"] == "v2"


class TestLambdaAdapterTraceId:
    """Tests for Lambda adapter trace ID extraction."""

    def test_extract_trace_id_from_xray_header(self) -> None:
        """Test extracting X-Ray trace ID from headers."""

        event: dict[str, object] = {"headers": {"X-Amzn-Trace-Id": "Root=1-abc-def"}}

        result = get_trace_id_from_header(event)

        assert result == "Root=1-abc-def"

    def test_extract_trace_id_from_request_id_header(self) -> None:
        """Test extracting custom X-Request-ID header."""

        event: dict[str, object] = {"headers": {"X-Request-ID": "custom-123"}}

        result = get_trace_id_from_header(event)

        assert result == "custom-123"

    def test_extract_trace_id_from_correlation_id_header(self) -> None:
        """Test extracting custom X-Correlation-ID header."""

        event: dict[str, object] = {"headers": {"X-Correlation-ID": "corr-456"}}

        result = get_trace_id_from_header(event)

        assert result == "corr-456"

    def test_extract_trace_id_returns_none_when_missing(self) -> None:
        """Test returns None when no trace headers present."""

        event: dict[str, object] = {"headers": {"Content-Type": "application/json"}}

        result = get_trace_id_from_header(event)

        assert result is None

    def test_extract_trace_id_handles_missing_headers(self) -> None:
        """Test handles event with no headers key."""

        event: dict[str, object] = {}

        result = get_trace_id_from_header(event)

        assert result is None


class TestLambdaAdapterUserExtraction:
    """Tests for Lambda adapter user ID extraction."""

    def test_extracts_user_id_from_claims(self) -> None:
        """Test extracting user ID from Cognito claims."""

        event: dict[str, object] = {
            "requestContext": {"authorizer": {"claims": {"sub": "cognito-user-123"}}}
        }
        context = MagicMock()
        context.aws_request_id = "req-123"
        context.function_name = "func"
        context.function_version = "v1"

        set_lambda_context(event, context)

        extra = get_extra_context()
        assert extra["user_id"] == "cognito-user-123"

    def test_extracts_user_id_from_principal_id(self) -> None:
        """Test extracting user ID from custom authorizer principalId."""

        event: dict[str, object] = {
            "requestContext": {"authorizer": {"principalId": "custom-principal-456"}}
        }
        context = MagicMock()
        context.aws_request_id = "req-123"
        context.function_name = "func"
        context.function_version = "v1"

        set_lambda_context(event, context)

        extra = get_extra_context()
        assert extra["user_id"] == "custom-principal-456"

    def test_skips_user_extraction_when_disabled(self) -> None:
        """Test user extraction can be disabled."""

        event: dict[str, object] = {
            "requestContext": {"authorizer": {"claims": {"sub": "should-not-extract"}}}
        }
        context = MagicMock()
        context.aws_request_id = "req-123"
        context.function_name = "func"
        context.function_version = "v1"

        set_lambda_context(event, context, extract_user_id=False)

        extra = get_extra_context()
        assert "user_id" not in extra
