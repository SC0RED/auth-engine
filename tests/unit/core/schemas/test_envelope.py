"""Tests for API response envelope schemas."""

from src.core.schemas.envelope import (
    ErrorBody,
    ErrorDetail,
    ErrorResponse,
    ResponseMeta,
    SuccessResponse,
)


class TestResponseMeta:
    """Tests for ResponseMeta schema."""

    def test_default_meta_has_timestamp(self):
        meta = ResponseMeta()

        assert meta.timestamp is not None
        assert len(meta.timestamp) > 0

    def test_default_meta_has_no_request_id(self):
        meta = ResponseMeta()

        assert meta.request_id is None

    def test_meta_with_request_id(self):
        meta = ResponseMeta(request_id="req-123")

        assert meta.request_id == "req-123"


class TestSuccessResponse:
    """Tests for SuccessResponse schema."""

    def test_wraps_data_with_meta(self):
        response = SuccessResponse(data={"user_id": "123"})

        assert response.data == {"user_id": "123"}
        assert response.meta.timestamp is not None

    def test_wraps_list_data(self):
        response = SuccessResponse(data=[1, 2, 3])

        assert response.data == [1, 2, 3]

    def test_wraps_string_data(self):
        response = SuccessResponse(data="hello")

        assert response.data == "hello"

    def test_custom_meta(self):
        meta = ResponseMeta(request_id="req-456")
        response = SuccessResponse(data={"ok": True}, meta=meta)

        assert response.meta.request_id == "req-456"

    def test_serializes_to_dict(self):
        response = SuccessResponse(data={"name": "test"})
        result = response.model_dump()

        assert "data" in result
        assert "meta" in result
        assert result["data"]["name"] == "test"


class TestErrorDetail:
    """Tests for ErrorDetail schema."""

    def test_creates_field_error(self):
        detail = ErrorDetail(field="email", message="This field is required")

        assert detail.field == "email"
        assert detail.message == "This field is required"


class TestErrorResponse:
    """Tests for ErrorResponse schema."""

    def test_creates_error_response(self):
        response = ErrorResponse(
            error=ErrorBody(
                code="VALIDATION_ERROR",
                message="Invalid input",
            ),
        )

        assert response.error.code == "VALIDATION_ERROR"
        assert response.error.message == "Invalid input"
        assert response.error.details == []
        assert response.meta.timestamp is not None

    def test_error_response_with_details(self):
        response = ErrorResponse(
            error=ErrorBody(
                code="VALIDATION_ERROR",
                message="Invalid input",
                details=[
                    ErrorDetail(field="email", message="Required"),
                    ErrorDetail(field="name", message="Too short"),
                ],
            ),
        )

        assert len(response.error.details) == 2
        assert response.error.details[0].field == "email"
        assert response.error.details[1].field == "name"

    def test_serializes_to_dict(self):
        response = ErrorResponse(
            error=ErrorBody(code="NOT_FOUND", message="User not found"),
        )
        result = response.model_dump()

        assert "error" in result
        assert "meta" in result
        assert result["error"]["code"] == "NOT_FOUND"
