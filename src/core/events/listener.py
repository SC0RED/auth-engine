"""EventBridge listener handler decorator.

Provides a decorator that wraps listener Lambda functions with standard
logging, error handling, and context management.

Design Patterns:
    - Decorator: Wraps handler functions with cross-cutting concerns
    - Template Method: Defines handler execution flow, delegates to implementation

Usage:
    from src.core.events.listener import create_listener_handler

    @create_listener_handler(service_name="app-email")
    async def handler(event_detail: dict[str, Any], context: LambdaContext) -> None:
        # Process the event detail
        pass
"""

from __future__ import annotations

import asyncio
import functools
from typing import TYPE_CHECKING, Any

from src.logging import get_logger
from src.logging.adapters.lambda_adapter import set_lambda_context_minimal
from src.logging.context import clear_context

if TYPE_CHECKING:
    from collections.abc import Callable, Coroutine


def create_listener_handler(
    service_name: str,
) -> Callable[
    [Callable[[dict[str, Any], Any], Coroutine[Any, Any, None]]],
    Callable[[dict[str, Any], Any], None],
]:
    """Create a listener handler decorator with standard processing.

    The decorator:
    1. Extracts the event detail from the EventBridge event
    2. Sets up Lambda logging context
    3. Logs handler start and completion
    4. Handles errors appropriately (log + re-raise for retry)
    5. Clears logging context in finally block

    Args:
        service_name: Name of the listener service for logging.

    Returns:
        A decorator function that wraps async listener handlers.

    Example:
        @create_listener_handler(service_name="app-audit")
        async def handler(event_detail: dict[str, Any], context: LambdaContext) -> None:
            # Process event_detail
            pass
    """
    logger = get_logger(f"listeners.{service_name}")

    def create_handler_wrapper(
        function: Callable[[dict[str, Any], Any], Coroutine[Any, Any, None]],
    ) -> Callable[[dict[str, Any], Any], None]:
        """Create a wrapper for the async handler function with synchronous entry point."""

        @functools.wraps(function)
        def run_handler(event: dict[str, Any], context: Any) -> None:
            """Synchronous entry point that runs the async handler."""
            try:
                # Set up minimal Lambda logging context
                set_lambda_context_minimal(context)

                # Extract the event detail from EventBridge event
                detail = event.get("detail", {})

                # Extract event metadata for logging
                event_name = detail.get("event_name", "unknown")
                event_id = detail.get("event_id", "unknown")

                logger.info(
                    f"Processing {event_name} event",
                    extra={
                        "extra_fields": {
                            "event_name": event_name,
                            "event_id": event_id,
                            "service_name": service_name,
                        },
                    },
                )

                # Run the async handler
                asyncio.run(function(detail, context))

                logger.info(
                    f"Completed {event_name} event",
                    extra={
                        "extra_fields": {
                            "event_name": event_name,
                            "event_id": event_id,
                            "service_name": service_name,
                        },
                    },
                )

            except Exception as error:
                # Log the error with full context
                logger.error(
                    f"Error processing event: {error!s}",
                    exc_info=True,
                    extra={
                        "extra_fields": {
                            "service_name": service_name,
                            "error_type": type(error).__name__,
                        },
                    },
                )
                # Re-raise for EventBridge retry mechanism
                raise

            finally:
                # Always clear logging context to prevent leaks across invocations
                clear_context()

        return run_handler

    return create_handler_wrapper
