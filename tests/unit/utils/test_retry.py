"""Tests for retry utilities."""

from dataclasses import FrozenInstanceError
from unittest.mock import MagicMock, patch

import pytest

from src.utils.retry import (
    DEFAULT_CONFIG,
    RetryConfig,
    RetryExhaustedError,
    create_retry_decorator,
    create_retry_for_exceptions,
)


class TestRetryConfig:
    """Tests for RetryConfig dataclass."""

    def test_default_values(self):
        """Test default configuration values."""
        config = RetryConfig()
        assert config.max_attempts == 3
        assert config.base_delay == 1.0
        assert config.max_delay == 60.0
        assert config.exponential_base == 2.0
        assert config.jitter is True

    def test_custom_values(self):
        """Test custom configuration values."""
        config = RetryConfig(
            max_attempts=5,
            base_delay=0.5,
            max_delay=30.0,
            exponential_base=3.0,
            jitter=False,
        )
        assert config.max_attempts == 5
        assert config.base_delay == 0.5
        assert config.max_delay == 30.0
        assert config.exponential_base == 3.0
        assert config.jitter is False

    def test_validation_max_attempts_must_be_positive(self):
        """Test that max_attempts must be at least 1."""
        with pytest.raises(ValueError, match="max_attempts must be at least 1"):
            RetryConfig(max_attempts=0)

    def test_validation_base_delay_non_negative(self):
        """Test that base_delay must be non-negative."""
        with pytest.raises(ValueError, match="base_delay must be non-negative"):
            RetryConfig(base_delay=-1.0)

    def test_validation_max_delay_greater_than_base(self):
        """Test that max_delay must be >= base_delay."""
        with pytest.raises(ValueError, match="max_delay must be >= base_delay"):
            RetryConfig(base_delay=10.0, max_delay=5.0)

    def test_config_is_immutable(self):
        """Test that config is frozen (immutable)."""
        config = RetryConfig()
        with pytest.raises(FrozenInstanceError):
            config.max_attempts = 10

    def test_calculate_delay_exponential_backoff(self):
        """Test exponential backoff calculation without jitter."""
        config = RetryConfig(base_delay=1.0, exponential_base=2.0, jitter=False)

        # attempt 1: 1.0 * 2^0 = 1.0
        assert config.calculate_delay(1) == 1.0
        # attempt 2: 1.0 * 2^1 = 2.0
        assert config.calculate_delay(2) == 2.0
        # attempt 3: 1.0 * 2^2 = 4.0
        assert config.calculate_delay(3) == 4.0
        # attempt 4: 1.0 * 2^3 = 8.0
        assert config.calculate_delay(4) == 8.0

    def test_calculate_delay_respects_max_delay(self):
        """Test that delay is capped at max_delay."""
        config = RetryConfig(base_delay=1.0, max_delay=5.0, jitter=False)

        # attempt 10: would be 512 without cap
        assert config.calculate_delay(10) == 5.0

    def test_calculate_delay_with_jitter(self):
        """Test that jitter adds variation to delay."""
        config = RetryConfig(base_delay=1.0, jitter=True)

        # Run multiple times and check that values vary
        delays = [config.calculate_delay(1) for _ in range(100)]

        # All delays should be within ±25% of base (0.75 to 1.25)
        assert all(0.75 <= d <= 1.25 for d in delays)

        # Delays should not all be the same (jitter adds randomness)
        assert len(set(delays)) > 1


class TestRetryExhaustedError:
    """Tests for RetryExhaustedError exception."""

    def test_exception_attributes(self):
        """Test exception stores all attributes."""
        original = ValueError("Original error")
        error = RetryExhaustedError(
            message="Operation failed",
            attempts=3,
            last_exception=original,
        )

        assert error.message == "Operation failed"
        assert error.attempts == 3
        assert error.last_exception is original

    def test_exception_str_format(self):
        """Test string representation includes all info."""
        original = ConnectionError("Network unavailable")
        error = RetryExhaustedError(
            message="API call failed",
            attempts=5,
            last_exception=original,
        )

        error_str = str(error)
        assert "API call failed" in error_str
        assert "5 attempts" in error_str
        assert "Network unavailable" in error_str


class TestCreateRetryDecorator:
    """Tests for create_retry_decorator function."""

    def test_success_on_first_attempt(self):
        """Test function succeeds without retry."""
        mock_func = MagicMock(return_value="success")

        @create_retry_decorator()
        def operation():
            return mock_func()

        result = operation()

        assert result == "success"
        mock_func.assert_called_once()

    @patch("src.utils.retry.time.sleep")
    def test_success_after_retry(self, mock_sleep):
        """Test function succeeds after transient failure."""
        mock_func = MagicMock(side_effect=[ConnectionError("fail"), "success"])

        @create_retry_decorator()
        def operation():
            return mock_func()

        result = operation()

        assert result == "success"
        assert mock_func.call_count == 2
        mock_sleep.assert_called_once()

    @patch("src.utils.retry.time.sleep")
    def test_exhausts_all_attempts(self, mock_sleep):
        """Test raises RetryExhaustedError after all attempts fail."""
        mock_func = MagicMock(side_effect=ConnectionError("persistent failure"))

        @create_retry_decorator(config=RetryConfig(max_attempts=3))
        def operation():
            return mock_func()

        with pytest.raises(RetryExhaustedError) as exc_info:
            operation()

        assert exc_info.value.attempts == 3
        assert mock_func.call_count == 3
        assert mock_sleep.call_count == 2  # No sleep after last attempt

    def test_does_not_retry_unexpected_exception(self):
        """Test non-retryable exceptions propagate immediately."""
        mock_func = MagicMock(side_effect=ValueError("not retryable"))

        @create_retry_decorator()
        def operation():
            return mock_func()

        with pytest.raises(ValueError, match="not retryable"):
            operation()

        mock_func.assert_called_once()

    @patch("src.utils.retry.time.sleep")
    def test_custom_retryable_exceptions(self, mock_sleep):
        """Test retry on custom exception types."""
        mock_func = MagicMock(side_effect=[KeyError("missing"), "success"])

        @create_retry_decorator(retryable_exceptions=(KeyError,))
        def operation():
            return mock_func()

        result = operation()

        assert result == "success"
        assert mock_func.call_count == 2

    @patch("src.utils.retry.time.sleep")
    def test_on_retry_callback(self, mock_sleep):
        """Test on_retry callback is called before each retry."""
        mock_func = MagicMock(
            side_effect=[ConnectionError("fail1"), ConnectionError("fail2"), "success"]
        )
        callback = MagicMock()

        @create_retry_decorator(on_retry=callback)
        def operation():
            return mock_func()

        result = operation()

        assert result == "success"
        assert callback.call_count == 2

        # Verify callback arguments
        calls = callback.call_args_list
        assert calls[0][0][0] == 1  # First retry, attempt 1
        assert isinstance(calls[0][0][1], ConnectionError)
        assert calls[1][0][0] == 2  # Second retry, attempt 2

    @patch("src.utils.retry.time.sleep")
    def test_preserves_function_metadata(self, mock_sleep):
        """Test decorator preserves function name and docstring."""

        @create_retry_decorator()
        def my_function():
            """My docstring."""
            return "result"

        assert my_function.__name__ == "my_function"
        assert my_function.__doc__ == "My docstring."

    @patch("src.utils.retry.time.sleep")
    def test_passes_arguments_correctly(self, mock_sleep):
        """Test arguments are passed to wrapped function."""
        mock_func = MagicMock(return_value="result")

        @create_retry_decorator()
        def operation(a, b, kwarg=None):
            return mock_func(a, b, kwarg=kwarg)

        operation("arg1", "arg2", kwarg="kwval")

        mock_func.assert_called_once_with("arg1", "arg2", kwarg="kwval")


class TestCreateRetryForExceptions:
    """Tests for create_retry_for_exceptions convenience function."""

    @patch("src.utils.retry.time.sleep")
    def test_retries_specified_exceptions(self, mock_sleep):
        """Test retry on specified exception types."""
        mock_func = MagicMock(side_effect=[KeyError("fail"), "success"])

        @create_retry_for_exceptions(KeyError, ValueError)
        def operation():
            return mock_func()

        result = operation()

        assert result == "success"
        assert mock_func.call_count == 2

    def test_does_not_retry_unspecified_exception(self):
        """Test unspecified exceptions propagate immediately."""
        mock_func = MagicMock(side_effect=TypeError("not retryable"))

        @create_retry_for_exceptions(KeyError, ValueError)
        def operation():
            return mock_func()

        with pytest.raises(TypeError, match="not retryable"):
            operation()

        mock_func.assert_called_once()

    @patch("src.utils.retry.time.sleep")
    def test_custom_max_attempts(self, mock_sleep):
        """Test custom max_attempts parameter."""
        mock_func = MagicMock(side_effect=KeyError("persistent"))

        @create_retry_for_exceptions(KeyError, max_attempts=5)
        def operation():
            return mock_func()

        with pytest.raises(RetryExhaustedError) as exc_info:
            operation()

        assert exc_info.value.attempts == 5
        assert mock_func.call_count == 5

    @patch("src.utils.retry.time.sleep")
    def test_uses_default_exceptions_when_none_specified(self, mock_sleep):
        """Test uses default retryable exceptions when none given."""
        mock_func = MagicMock(side_effect=[ConnectionError("fail"), "success"])

        @create_retry_for_exceptions()  # No exceptions specified
        def operation():
            return mock_func()

        result = operation()

        assert result == "success"
        assert mock_func.call_count == 2


class TestDefaultConfig:
    """Tests for default configuration."""

    def test_default_config_exists(self):
        """Test DEFAULT_CONFIG is available."""
        assert DEFAULT_CONFIG is not None
        assert isinstance(DEFAULT_CONFIG, RetryConfig)

    def test_default_config_has_sensible_values(self):
        """Test default config has reasonable defaults."""
        assert DEFAULT_CONFIG.max_attempts == 3
        assert DEFAULT_CONFIG.base_delay == 1.0
        assert DEFAULT_CONFIG.max_delay == 60.0
