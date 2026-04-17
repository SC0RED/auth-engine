"""Tests for listener decorator."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.core.events.listener import create_listener_handler


class TestListenerDecorator:
    """Tests for create_listener_handler decorator."""

    def test_decorator_extracts_event_detail(self) -> None:
        """Verify decorator extracts detail from EventBridge event."""
        # Create a test handler
        test_handler = AsyncMock()
        decorated = create_listener_handler("test-service")(test_handler)

        # Create EventBridge event
        event = {
            "detail": {
                "event_id": "evt-123",
                "event_name": "TestEvent",
                "payload": {"key": "value"},
            }
        }
        context = MagicMock()
        context.aws_request_id = "req-123"
        context.function_name = "test-function"
        context.function_version = "1"

        # Call decorated handler
        decorated(event, context)

        # Verify handler received the detail
        test_handler.assert_called_once()
        call_args = test_handler.call_args
        assert call_args[0][0] == event["detail"]

    @patch("src.core.events.listener.clear_context")
    def test_decorator_clears_context_on_success(self, mock_clear: MagicMock) -> None:
        """Verify decorator clears logging context after success."""
        test_handler = AsyncMock()
        decorated = create_listener_handler("test-service")(test_handler)

        event = {"detail": {"event_name": "TestEvent"}}
        context = MagicMock()
        context.aws_request_id = "req-123"
        context.function_name = "test-function"
        context.function_version = "1"

        decorated(event, context)

        mock_clear.assert_called_once()

    @patch("src.core.events.listener.clear_context")
    def test_decorator_clears_context_on_error(self, mock_clear: MagicMock) -> None:
        """Verify decorator clears logging context even after error."""
        test_handler = AsyncMock(side_effect=ValueError("test error"))
        decorated = create_listener_handler("test-service")(test_handler)

        event = {"detail": {"event_name": "TestEvent"}}
        context = MagicMock()
        context.aws_request_id = "req-123"
        context.function_name = "test-function"
        context.function_version = "1"

        with pytest.raises(ValueError, match="test error"):
            decorated(event, context)

        # Context should still be cleared
        mock_clear.assert_called_once()

    def test_decorator_reraises_exceptions(self) -> None:
        """Verify decorator re-raises exceptions for EventBridge retry."""
        test_handler = AsyncMock(side_effect=RuntimeError("handler error"))
        decorated = create_listener_handler("test-service")(test_handler)

        event = {"detail": {"event_name": "TestEvent"}}
        context = MagicMock()
        context.aws_request_id = "req-123"
        context.function_name = "test-function"
        context.function_version = "1"

        with pytest.raises(RuntimeError, match="handler error"):
            decorated(event, context)
