"""Example test to verify test infrastructure works."""

from typing import Protocol

from src.constants import MAX_RETRY_ATTEMPTS, SERVICE_NAME
from src.types import LambdaContext, LambdaEvent, LambdaResponse


def test_constants_are_defined() -> None:
    """Verify constants are accessible and have expected values."""
    assert SERVICE_NAME == "app"
    assert MAX_RETRY_ATTEMPTS == 3


def test_types_are_defined() -> None:
    """Verify type definitions work."""
    # Test LambdaResponse
    response: LambdaResponse = {"statusCode": 200, "body": "OK"}
    assert response["statusCode"] == 200

    # Test LambdaEvent
    event: LambdaEvent = {"key": "value"}
    assert event["key"] == "value"

    # Test LambdaContext is a Protocol with expected method
    assert LambdaContext is not None
    assert issubclass(LambdaContext, Protocol)
    assert hasattr(LambdaContext, "get_remaining_time_in_millis")
