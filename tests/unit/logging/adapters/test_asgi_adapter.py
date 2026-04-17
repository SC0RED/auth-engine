"""Tests for ASGI logging middleware."""

import logging
from unittest.mock import MagicMock, patch

import pytest

from src.logging import (
    clear_context,
    get_correlation_id,
    get_extra_context,
)
from src.logging.adapters.asgi_adapter import (
    LoggingMiddleware,
    create_logging_middleware,
)
from src.logging.logger import reset_logging


@pytest.fixture(autouse=True)
def reset_logging_state() -> None:
    """Reset logging state before each test."""
    reset_logging()
    clear_context()

    # Reset the ASGI adapter logger to avoid state pollution from other tests
    adapter_logger = logging.getLogger("src.logging.adapters.asgi_adapter")
    adapter_logger.handlers.clear()
    adapter_logger.setLevel(logging.NOTSET)
    adapter_logger.propagate = True


class TestASGIMiddleware:
    """Tests for ASGI logging middleware."""

    @pytest.mark.asyncio
    async def test_middleware_sets_correlation_id_from_header(self) -> None:
        """Test middleware extracts correlation ID from request header."""

        app_called = False
        captured_corr_id = None

        async def mock_app(
            scope: dict[str, object],
            receive: object,
            send: object,
        ) -> None:
            nonlocal app_called, captured_corr_id
            app_called = True
            captured_corr_id = get_correlation_id()

        middleware = LoggingMiddleware(
            mock_app,
            log_requests=False,
            log_responses=False,
        )

        scope: dict[str, object] = {
            "type": "http",
            "method": "GET",
            "path": "/test",
            "headers": [(b"x-request-id", b"header-corr-123")],
        }

        await middleware(scope, lambda: None, lambda x: None)

        assert app_called
        assert captured_corr_id == "header-corr-123"

    @pytest.mark.asyncio
    async def test_middleware_generates_correlation_id_when_missing(self) -> None:
        """Test middleware generates UUID when no header present."""

        captured_corr_id = None

        async def mock_app(
            scope: dict[str, object],
            receive: object,
            send: object,
        ) -> None:
            nonlocal captured_corr_id
            captured_corr_id = get_correlation_id()

        middleware = LoggingMiddleware(
            mock_app,
            log_requests=False,
            log_responses=False,
        )

        scope: dict[str, object] = {
            "type": "http",
            "method": "GET",
            "path": "/test",
            "headers": [],
        }

        await middleware(scope, lambda: None, lambda x: None)

        assert captured_corr_id is not None
        assert captured_corr_id != ""
        # Should be a UUID
        parts = captured_corr_id.split("-")
        assert len(parts) == 5

    @pytest.mark.asyncio
    async def test_middleware_skips_non_http_requests(self) -> None:
        """Test middleware passes through non-HTTP requests."""

        app_called = False

        async def mock_app(
            scope: dict[str, object],
            receive: object,
            send: object,
        ) -> None:
            nonlocal app_called
            app_called = True

        middleware = LoggingMiddleware(mock_app)

        scope: dict[str, object] = {"type": "websocket"}

        await middleware(scope, lambda: None, lambda x: None)

        assert app_called

    @pytest.mark.asyncio
    async def test_middleware_sets_request_context(self) -> None:
        """Test middleware sets request metadata in context."""

        captured_context: dict[str, object] = {}

        async def mock_app(
            scope: dict[str, object],
            receive: object,
            send: object,
        ) -> None:
            nonlocal captured_context
            captured_context = get_extra_context()

        middleware = LoggingMiddleware(
            mock_app,
            log_requests=False,
            log_responses=False,
        )

        scope: dict[str, object] = {
            "type": "http",
            "method": "POST",
            "path": "/api/users",
            "headers": [],
            "query_string": b"page=1",
            "client": ("192.168.1.1", 12345),
        }

        await middleware(scope, lambda: None, lambda x: None)

        assert captured_context["http_method"] == "POST"
        assert captured_context["path"] == "/api/users"
        assert captured_context["query_string"] == "page=1"
        assert captured_context["client_ip"] == "192.168.1.1"

    @pytest.mark.asyncio
    async def test_middleware_extracts_forwarded_ip(self) -> None:
        """Test middleware extracts client IP from X-Forwarded-For."""

        captured_context: dict[str, object] = {}

        async def mock_app(
            scope: dict[str, object],
            receive: object,
            send: object,
        ) -> None:
            nonlocal captured_context
            captured_context = get_extra_context()

        middleware = LoggingMiddleware(
            mock_app,
            log_requests=False,
            log_responses=False,
        )

        scope: dict[str, object] = {
            "type": "http",
            "method": "GET",
            "path": "/test",
            "headers": [(b"x-forwarded-for", b"10.0.0.1, 172.16.0.1")],
            "client": ("192.168.1.1", 12345),
        }

        await middleware(scope, lambda: None, lambda x: None)

        assert captured_context["client_ip"] == "10.0.0.1"

    @pytest.mark.asyncio
    async def test_middleware_clears_context_after_request(self) -> None:
        """Test middleware clears context after request completes."""

        async def mock_app(
            scope: dict[str, object],
            receive: object,
            send: object,
        ) -> None:
            pass

        middleware = LoggingMiddleware(
            mock_app,
            log_requests=False,
            log_responses=False,
        )

        scope: dict[str, object] = {
            "type": "http",
            "method": "GET",
            "path": "/test",
            "headers": [(b"x-request-id", b"should-be-cleared")],
        }

        await middleware(scope, lambda: None, lambda x: None)

        # Context should be cleared after request
        assert get_correlation_id() == ""
        assert get_extra_context() == {}

    @pytest.mark.asyncio
    async def test_middleware_logs_request_and_response(self) -> None:
        """Test middleware logs request start and completion."""
        response_started = False

        async def mock_app(
            scope: dict[str, object],
            receive: object,
            send: object,
        ) -> None:
            nonlocal response_started
            # Simulate sending response
            await send({"type": "http.response.start", "status": 200})
            response_started = True
            await send({"type": "http.response.body", "body": b"OK"})

        middleware = LoggingMiddleware(
            mock_app,
            log_requests=True,
            log_responses=True,
        )

        scope: dict[str, object] = {
            "type": "http",
            "method": "GET",
            "path": "/test",
            "headers": [],
        }

        messages_sent: list[dict[str, object]] = []

        async def mock_send(message: dict[str, object]) -> None:
            messages_sent.append(message)

        mock_logger = MagicMock()
        with patch("src.logging.adapters.asgi_adapter.logger", mock_logger):
            await middleware(scope, lambda: None, mock_send)

        assert response_started

        # Verify request_started and request_completed were logged
        log_events = [
            call.kwargs.get("extra", {}).get("event") for call in mock_logger.info.call_args_list
        ]
        assert "request_started" in log_events
        assert "request_completed" in log_events


class TestASGIMiddlewareFactory:
    """Tests for ASGI middleware factory function."""

    def test_create_logging_middleware_returns_configured_class(self) -> None:
        """Test factory creates properly configured middleware class."""

        middleware_class = create_logging_middleware(
            log_requests=False,
            log_responses=True,
        )

        async def mock_app(
            scope: dict[str, object],
            receive: object,
            send: object,
        ) -> None:
            pass

        instance = middleware_class(mock_app)

        assert instance.log_requests is False
        assert instance.log_responses is True
