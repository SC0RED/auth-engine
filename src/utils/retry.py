"""Retry utilities with exponential backoff for transient failures.

This module provides decorators for retrying operations that may fail due to
transient errors (network issues, rate limiting, temporary unavailability).

Design Patterns:
    - Decorator Pattern: Wraps functions with retry behavior transparently
    - Strategy Pattern: Configurable backoff strategies via RetryConfig

Principles:
    - Only retry transient/recoverable errors
    - Use exponential backoff to avoid thundering herd
    - Log retry attempts for observability
    - Fail fast after max attempts (no infinite retries)

Usage:
    from src.utils.retry import create_retry_decorator, create_retry_for_exceptions

    # Simple retry with defaults (3 attempts, exponential backoff)
    @create_retry_decorator()
    def fetch_data():
        return requests.get("https://api.example.com/data")

    # Retry only specific exceptions
    @create_retry_for_exceptions(ConnectionError, TimeoutError, max_attempts=5)
    def call_external_service():
        return client.invoke()

    # Custom configuration
    config = RetryConfig(max_attempts=5, base_delay=0.5, max_delay=30.0)
    @create_retry_decorator(config=config)
    def important_operation():
        return perform_critical_task()

AWS Integration:
    For AWS services, retry on throttling errors:

    from botocore.exceptions import ClientError

    @create_retry_for_exceptions(ClientError, max_attempts=3)
    def dynamodb_operation(table, item):
        return table.put_item(Item=item)
"""

from __future__ import annotations

import logging
import secrets
import time
from dataclasses import dataclass
from functools import wraps
from typing import TYPE_CHECKING, ParamSpec, TypeVar

if TYPE_CHECKING:
    from collections.abc import Callable

# Type variables for generic decorator
P = ParamSpec("P")
T = TypeVar("T")

# Module logger - uses src.logging if configured, falls back to standard
logger = logging.getLogger(__name__)

# Secure random generator for jitter
_secure_random = secrets.SystemRandom()


class RetryExhaustedError(Exception):
    """Raised when all retry attempts have been exhausted.

    Attributes:
        message: Description of the failure.
        attempts: Number of attempts made.
        last_exception: The last exception that caused the retry to fail.
    """

    def __init__(
        self,
        message: str,
        attempts: int,
        last_exception: Exception,
    ) -> None:
        """Initialize RetryExhaustedError.

        Args:
            message: Description of what failed.
            attempts: Total number of attempts made.
            last_exception: The exception from the final attempt.
        """
        super().__init__(message)
        self.message = message
        self.attempts = attempts
        self.last_exception = last_exception

    def __str__(self) -> str:
        """Return string representation with context."""
        return f"{self.message} after {self.attempts} attempts: {self.last_exception}"


@dataclass(frozen=True)
class RetryConfig:
    """Configuration for retry behavior.

    Uses exponential backoff with jitter to avoid thundering herd problem.

    Attributes:
        max_attempts: Maximum number of attempts (including initial).
        base_delay: Initial delay in seconds before first retry.
        max_delay: Maximum delay cap in seconds.
        exponential_base: Base for exponential calculation (default 2).
        jitter: Whether to add random jitter to delays.

    Example:
        # Retry up to 5 times with delays: ~1s, ~2s, ~4s, ~8s
        config = RetryConfig(max_attempts=5, base_delay=1.0)

        # More aggressive retry for critical operations
        config = RetryConfig(max_attempts=10, base_delay=0.1, max_delay=60.0)
    """

    max_attempts: int = 3
    base_delay: float = 1.0
    max_delay: float = 60.0
    exponential_base: float = 2.0
    jitter: bool = True

    def __post_init__(self) -> None:
        """Validate configuration values."""
        if self.max_attempts < 1:
            error_message = "max_attempts must be at least 1"
            raise ValueError(error_message)
        if self.base_delay < 0:
            error_message = "base_delay must be non-negative"
            raise ValueError(error_message)
        if self.max_delay < self.base_delay:
            error_message = "max_delay must be >= base_delay"
            raise ValueError(error_message)

    def calculate_delay(self, attempt: int) -> float:
        """Calculate delay for a given attempt number.

        Args:
            attempt: The attempt number (1-indexed).

        Returns:
            Delay in seconds before next retry.
        """
        # Exponential backoff: base_delay * (exponential_base ^ attempt)
        delay = self.base_delay * (self.exponential_base ** (attempt - 1))

        # Cap at max_delay
        delay = min(delay, self.max_delay)

        # Add jitter (±25%) to avoid thundering herd
        if self.jitter:
            jitter_range = delay * 0.25
            delay += _secure_random.uniform(-jitter_range, jitter_range)

        return max(0, delay)


# Default configuration - sensible defaults for most use cases
DEFAULT_CONFIG = RetryConfig()

# Exceptions that are always considered retryable (transient errors)
DEFAULT_RETRYABLE_EXCEPTIONS: tuple[type[Exception], ...] = (
    ConnectionError,
    TimeoutError,
    OSError,  # Includes network-related errors
)


def create_retry_decorator(
    config: RetryConfig | None = None,
    *,
    retryable_exceptions: tuple[type[Exception], ...] | None = None,
    on_retry: Callable[[int, Exception, float], None] | None = None,
) -> Callable[[Callable[P, T]], Callable[P, T]]:
    """Create a decorator that retries a function with exponential backoff.

    This decorator wraps a function to automatically retry on failure with
    configurable exponential backoff. It's designed for transient failures
    where retrying may succeed.

    Args:
        config: Retry configuration. Uses DEFAULT_CONFIG if not provided.
        retryable_exceptions: Tuple of exception types to retry on.
            Defaults to common transient errors (ConnectionError, TimeoutError).
        on_retry: Optional callback called before each retry with
            (attempt_number, exception, delay_seconds).

    Returns:
        Decorated function that implements retry logic.

    Raises:
        RetryExhaustedError: When all retry attempts fail.

    Example:
        @create_retry_decorator()
        def fetch_user(user_id: str) -> dict:
            response = requests.get(f"/users/{user_id}")
            response.raise_for_status()
            return response.json()

        # With custom config
        @create_retry_decorator(config=RetryConfig(max_attempts=5))
        def critical_operation():
            return perform_important_task()

        # With retry callback for logging/metrics
        def log_retry(attempt: int, exc: Exception, delay: float):
            logger.warning(f"Retry {attempt}: {exc}, waiting {delay:.2f}s")

        @create_retry_decorator(on_retry=log_retry)
        def monitored_operation():
            return call_service()
    """
    effective_config = config or DEFAULT_CONFIG
    effective_exceptions = retryable_exceptions or DEFAULT_RETRYABLE_EXCEPTIONS

    def build_retry_wrapper(func: Callable[P, T]) -> Callable[P, T]:
        @wraps(func)
        def execute_with_retry(*args: P.args, **kwargs: P.kwargs) -> T:
            last_exception: Exception | None = None

            for attempt in range(1, effective_config.max_attempts + 1):
                try:
                    return func(*args, **kwargs)
                except effective_exceptions as e:
                    last_exception = e

                    # If this was the last attempt, don't sleep
                    if attempt == effective_config.max_attempts:
                        break

                    delay = effective_config.calculate_delay(attempt)

                    # Log the retry attempt
                    logger.warning(
                        "Retry attempt %d/%d for %s: %s (waiting %.2fs)",
                        attempt,
                        effective_config.max_attempts,
                        func.__name__,
                        str(e),
                        delay,
                    )

                    # Call optional callback
                    if on_retry:
                        on_retry(attempt, e, delay)

                    time.sleep(delay)

            # All attempts exhausted
            raise RetryExhaustedError(
                message=f"Function {func.__name__} failed",
                attempts=effective_config.max_attempts,
                last_exception=last_exception or Exception("Unknown error"),
            )

        return execute_with_retry

    return build_retry_wrapper


def create_retry_for_exceptions(
    *exceptions: type[Exception],
    max_attempts: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 60.0,
) -> Callable[[Callable[P, T]], Callable[P, T]]:
    """Create a retry decorator for specific exceptions.

    This is a simpler interface for common use cases where you just want
    to specify which exceptions to retry.

    Args:
        *exceptions: Exception types to retry on.
        max_attempts: Maximum retry attempts.
        base_delay: Initial delay in seconds.
        max_delay: Maximum delay cap in seconds.

    Returns:
        Decorated function with retry logic.

    Example:
        from botocore.exceptions import ClientError

        @create_retry_for_exceptions(ClientError, ConnectionError)
        def call_aws_service():
            return dynamodb.get_item(Key={"pk": "123"})

        @create_retry_for_exceptions(ValueError, KeyError, max_attempts=5)
        def parse_response(data: dict) -> Result:
            return Result.from_dict(data)
    """
    if not exceptions:
        exceptions = DEFAULT_RETRYABLE_EXCEPTIONS

    config = RetryConfig(
        max_attempts=max_attempts,
        base_delay=base_delay,
        max_delay=max_delay,
    )

    return create_retry_decorator(config=config, retryable_exceptions=exceptions)
