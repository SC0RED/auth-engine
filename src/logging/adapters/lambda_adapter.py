"""Lambda adapter for logging context.

This module provides functions to extract context from Lambda events and context
objects and set them in the logging context.

Usage:
    from src.logging import setup_logging, get_logger
    from src.logging.adapters.lambda_adapter import set_lambda_context

    # Configure once at module level (cold start)
    setup_logging()
    logger = get_logger(__name__)

    def handler(event, context):
        # Set context at the start of each invocation
        set_lambda_context(event, context)

        logger.info("Processing request")
        # Output includes correlation_id from context.aws_request_id
        ...
"""

from typing import Any, Protocol

from src.logging.context import set_correlation_id, set_extra_context


class LambdaContext(Protocol):
    """Protocol for AWS Lambda context object.

    This allows type checking without importing aws-lambda-powertools or
    creating a hard dependency on Lambda-specific packages.
    """

    aws_request_id: str
    function_name: str
    function_version: str
    memory_limit_in_mb: int
    invoked_function_arn: str
    log_group_name: str
    log_stream_name: str


def set_lambda_context(
    event: dict[str, Any],
    context: LambdaContext,
    *,
    extract_user_id: bool = True,
) -> None:
    """Set logging context from Lambda event and context.

    This extracts relevant information and sets it in the logging context
    so all subsequent log messages include this information.

    Args:
        event: Lambda event dictionary.
        context: Lambda context object.
        extract_user_id: Whether to attempt to extract user ID from event.

    The following fields are set in context:
        - correlation_id: From context.aws_request_id
        - function_name: Lambda function name
        - function_version: Lambda function version
        - Additional fields from event (request_id, user_id if present)
    """
    # Use AWS request ID as correlation ID
    set_correlation_id(context.aws_request_id)

    # Set function metadata
    extra: dict[str, Any] = {
        "function_name": context.function_name,
        "function_version": context.function_version,
    }

    # Extract request context from API Gateway events
    request_context = event.get("requestContext", {})
    if request_context:
        # API Gateway request ID (different from Lambda request ID)
        if api_request_id := request_context.get("requestId"):
            extra["api_request_id"] = api_request_id

        # HTTP method and path for API Gateway
        if http_method := event.get("httpMethod"):
            extra["http_method"] = http_method
        if path := event.get("path"):
            extra["path"] = path

        # Extract user ID from authorizer context if present
        if extract_user_id:
            authorizer = request_context.get("authorizer", {})
            user_id = authorizer.get("claims", {}).get("sub")
            if not user_id:
                user_id = authorizer.get("principalId")
            if user_id:
                extra["user_id"] = user_id

    set_extra_context(**extra)


def set_lambda_context_minimal(context: LambdaContext) -> None:
    """Set minimal logging context from Lambda context only.

    Use this for non-API Gateway Lambda invocations (SQS, SNS, EventBridge, etc.)
    where the event structure varies.

    Args:
        context: Lambda context object.
    """
    set_correlation_id(context.aws_request_id)
    set_extra_context(
        function_name=context.function_name,
        function_version=context.function_version,
    )


def get_trace_id_from_header(event: dict[str, Any]) -> str | None:
    """Get X-Ray trace ID or custom trace header from event.

    Checks for:
    1. X-Amzn-Trace-Id header (AWS X-Ray)
    2. X-Request-ID header (custom)
    3. X-Correlation-ID header (custom)

    Args:
        event: Lambda event dictionary.

    Returns:
        Trace ID if found, None otherwise.
    """
    raw_headers: dict[str, str] | None = event.get("headers")
    headers: dict[str, str] = raw_headers or {}

    # Normalize header keys to lowercase for case-insensitive lookup
    headers_lower: dict[str, str] = {k.lower(): v for k, v in headers.items()}

    # Check for trace headers in order of preference
    for header in ["x-amzn-trace-id", "x-request-id", "x-correlation-id"]:
        trace_id: str | None = headers_lower.get(header)
        if trace_id:
            return trace_id

    return None
