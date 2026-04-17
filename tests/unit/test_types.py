"""Tests for type definitions."""

from src.types import LambdaContext, LambdaEvent, LambdaResponse


class TestLambdaTypes:
    """Tests for Lambda type definitions."""

    def test_lambda_response_is_typed_dict(self) -> None:
        response: LambdaResponse = {"statusCode": 200, "body": "ok"}

        assert response["statusCode"] == 200
        assert response["body"] == "ok"

    def test_lambda_event_is_dict(self) -> None:
        event: LambdaEvent = {"key": "value"}

        assert event["key"] == "value"

    def test_lambda_context_is_protocol(self) -> None:
        annotations = LambdaContext.__protocol_attrs__
        assert "function_name" in annotations
        assert "aws_request_id" in annotations
