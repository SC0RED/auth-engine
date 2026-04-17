"""Log formatters for different output formats.

Provides two formatters:
- JSONFormatter: Structured JSON output for production (CloudWatch, Datadog, ELK)
- HumanFormatter: Human-readable output for local development
"""

import json
import logging
import traceback
from datetime import UTC, datetime
from typing import Any, ClassVar

from src.logging.context import get_correlation_id, get_extra_context

# Standard LogRecord attributes to exclude from extra fields
_STANDARD_LOG_ATTRS: frozenset[str] = frozenset(
    {
        "name",
        "msg",
        "args",
        "created",
        "filename",
        "funcName",
        "levelname",
        "levelno",
        "lineno",
        "module",
        "msecs",
        "pathname",
        "process",
        "processName",
        "relativeCreated",
        "stack_info",
        "exc_info",
        "exc_text",
        "thread",
        "threadName",
        "taskName",
        "message",
    }
)

# Maximum length for logger name in human format before truncation
_MAX_LOGGER_NAME_LENGTH = 30


class JSONFormatter(logging.Formatter):
    """Format log records as JSON for structured logging.

    Output is compatible with:
    - CloudWatch Logs Insights (can query by any field)
    - Datadog Log Management
    - ELK Stack (Elasticsearch, Logstash, Kibana)
    - Any JSON-based log aggregator

    Example output:
        {
            "timestamp": "2025-01-20T10:30:00.000Z",
            "level": "INFO",
            "logger": "src.services.signal_service",
            "message": "Processing signal",
            "correlation_id": "abc-123",
            "service": "app",
            "module": "signal_service",
            "function": "process",
            "line": 42,
            "user_id": "user-456"
        }
    """

    def __init__(
        self,
        *,
        service_name: str = "app",
        include_timestamp: bool = True,
        include_location: bool = True,
    ) -> None:
        """Initialize the JSON formatter.

        Args:
            service_name: Service identifier for log aggregation.
            include_timestamp: Whether to include timestamp field.
            include_location: Whether to include module/function/line fields.
        """
        super().__init__()
        self._service_name = service_name
        self._include_timestamp = include_timestamp
        self._include_location = include_location

    def format(self, record: logging.LogRecord) -> str:
        """Format the log record as a JSON string."""
        log_entry: dict[str, Any] = {}

        # Timestamp (ISO 8601 format with UTC)
        if self._include_timestamp:
            log_entry["timestamp"] = datetime.now(UTC).isoformat(timespec="milliseconds")

        # Core fields
        log_entry["level"] = record.levelname
        log_entry["logger"] = record.name
        log_entry["message"] = record.getMessage()

        # Correlation ID for request tracing
        corr_id = get_correlation_id()
        if corr_id:
            log_entry["correlation_id"] = corr_id

        # Service identifier
        log_entry["service"] = self._service_name

        # Code location
        if self._include_location:
            log_entry["module"] = record.module
            log_entry["function"] = record.funcName
            log_entry["line"] = record.lineno

        # Extra context from contextvars
        extra_context = get_extra_context()
        if extra_context:
            log_entry.update(extra_context)

        # Extra fields passed via logger.info(..., extra={"field": "value"})
        extra_fields = {
            key: value
            for key, value in record.__dict__.items()
            if key not in _STANDARD_LOG_ATTRS and not key.startswith("_")
        }
        log_entry.update(extra_fields)

        # Exception info
        if record.exc_info:
            log_entry["exception"] = {
                "type": record.exc_info[0].__name__ if record.exc_info[0] else "Unknown",
                "message": str(record.exc_info[1]) if record.exc_info[1] else "",
                "traceback": traceback.format_exception(*record.exc_info),
            }

        return json.dumps(log_entry, default=str)


class HumanFormatter(logging.Formatter):
    """Format log records for human readability in development.

    Example output:
        2025-01-20 10:30:00 | INFO | src.services.signal | Processing signal
    """

    # ANSI color codes for terminal output
    COLORS: ClassVar[dict[str, str]] = {
        "DEBUG": "\033[36m",  # Cyan
        "INFO": "\033[32m",  # Green
        "WARNING": "\033[33m",  # Yellow
        "ERROR": "\033[31m",  # Red
        "CRITICAL": "\033[35m",  # Magenta
    }
    RESET: ClassVar[str] = "\033[0m"

    def __init__(self, *, use_colors: bool = True) -> None:
        """Initialize the human formatter.

        Args:
            use_colors: Whether to use ANSI colors in output.
        """
        super().__init__()
        self._use_colors = use_colors

    def format(self, record: logging.LogRecord) -> str:
        """Format the log record for human readability."""
        # Timestamp
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # Level with padding and optional color
        level = record.levelname
        if self._use_colors:
            color = self.COLORS.get(level, "")
            level_string = f"{color}{level:<8}{self.RESET}"
        else:
            level_string = f"{level:<8}"

        # Logger name (truncate if too long)
        logger_name = record.name
        if len(logger_name) > _MAX_LOGGER_NAME_LENGTH:
            truncate_at = _MAX_LOGGER_NAME_LENGTH - 3  # Account for "..."
            logger_name = "..." + logger_name[-truncate_at:]

        # Message
        message = record.getMessage()

        # Build context string from correlation ID and extra context
        context_parts: list[str] = []

        corr_id = get_correlation_id()
        if corr_id:
            context_parts.append(f"correlation_id={corr_id}")

        extra_context = get_extra_context()
        for key, value in extra_context.items():
            context_parts.append(f"{key}={value}")

        # Extra fields from record
        for key, value in record.__dict__.items():
            if key not in _STANDARD_LOG_ATTRS and not key.startswith("_"):
                context_parts.append(f"{key}={value}")

        context_string = " ".join(context_parts)

        # Build final message
        parts = [timestamp, "|", level_string, "|", f"{logger_name:<30}", "|", message]
        if context_string:
            parts.extend(["|", context_string])

        result = " ".join(parts)

        # Add exception info if present
        if record.exc_info:
            result += "\n" + "".join(traceback.format_exception(*record.exc_info))

        return result
