"""Tests for Cognito service."""

from unittest.mock import MagicMock

import pytest

from src.exceptions import (
    AuthenticationError,
    ConflictError,
    NotFoundError,
    RateLimitError,
    AppError,
    ValidationError,
)
from src.user_management.services.cognito_service import CognitoService


def _make_cognito_exception(error_code, message="Test error"):
    error = Exception(message)
    error.response = {"Error": {"Code": error_code, "Message": message}}
    return error


def _make_client_with_exceptions():
    client = MagicMock()

    exception_classes = {}
    for name in [
        "UserNotFoundException",
        "NotAuthorizedException",
        "InvalidPasswordException",
        "UsernameExistsException",
        "TooManyRequestsException",
        "LimitExceededException",
        "CodeMismatchException",
        "ExpiredCodeException",
    ]:
        exc_class = type(name, (Exception,), {})
        exception_classes[name] = exc_class

    exceptions_mock = MagicMock()
    for name, cls in exception_classes.items():
        setattr(exceptions_mock, name, cls)

    client.exceptions = exceptions_mock
    client._exception_classes = exception_classes
    return client, exception_classes


class TestInitiateAuthentication:
    """Tests for initiate_authentication method."""

    @pytest.mark.asyncio
    async def test_initiate_authentication_success(self) -> None:
        client, _ = _make_client_with_exceptions()
        client.initiate_auth = MagicMock(
            return_value={"AuthenticationResult": {"AccessToken": "test-token"}}
        )
        service = CognitoService(client=client, user_pool_id="pool-id", client_id="client-id")

        result = await service.initiate_authentication("testuser", "password123")

        assert result["AuthenticationResult"]["AccessToken"] == "test-token"

    @pytest.mark.asyncio
    async def test_initiate_authentication_user_not_found_raises_not_found(self) -> None:
        client, exc_classes = _make_client_with_exceptions()
        error = exc_classes["UserNotFoundException"]("User not found")
        error.response = {"Error": {"Message": "User not found"}}
        client.initiate_auth = MagicMock(side_effect=error)
        service = CognitoService(client=client, user_pool_id="pool-id", client_id="client-id")

        with pytest.raises(NotFoundError):
            await service.initiate_authentication("unknown", "password")

    @pytest.mark.asyncio
    async def test_initiate_authentication_not_authorized_raises_auth_error(self) -> None:
        client, exc_classes = _make_client_with_exceptions()
        error = exc_classes["NotAuthorizedException"]("Bad creds")
        error.response = {"Error": {"Message": "Bad creds"}}
        client.initiate_auth = MagicMock(side_effect=error)
        service = CognitoService(client=client, user_pool_id="pool-id", client_id="client-id")

        with pytest.raises(AuthenticationError):
            await service.initiate_authentication("testuser", "wrong-password")


class TestAdminCreateUser:
    """Tests for admin_create_user method."""

    @pytest.mark.asyncio
    async def test_admin_create_user_success(self) -> None:
        client, _ = _make_client_with_exceptions()
        client.admin_create_user = MagicMock(return_value={"User": {"Username": "newuser"}})
        service = CognitoService(client=client, user_pool_id="pool-id", client_id="client-id")

        result = await service.admin_create_user("newuser", "new@example.com", "TempPass1!")

        assert result["User"]["Username"] == "newuser"

    @pytest.mark.asyncio
    async def test_admin_create_user_exists_raises_conflict(self) -> None:
        client, exc_classes = _make_client_with_exceptions()
        error = exc_classes["UsernameExistsException"]("User exists")
        error.response = {"Error": {"Message": "User exists"}}
        client.admin_create_user = MagicMock(side_effect=error)
        service = CognitoService(client=client, user_pool_id="pool-id", client_id="client-id")

        with pytest.raises(ConflictError):
            await service.admin_create_user("existing", "existing@example.com", "TempPass1!")


class TestPasswordOperations:
    """Tests for password-related Cognito operations."""

    @pytest.mark.asyncio
    async def test_admin_set_user_password_success(self) -> None:
        client, _ = _make_client_with_exceptions()
        client.admin_set_user_password = MagicMock(return_value={})  # gitleaks:ignore
        service = CognitoService(client=client, user_pool_id="pool-id", client_id="client-id")

        await service.admin_set_user_password("testuser", "NewPass1!")

    @pytest.mark.asyncio
    async def test_invalid_password_raises_validation_error(self) -> None:
        client, exc_classes = _make_client_with_exceptions()
        error = exc_classes["InvalidPasswordException"]("Password too weak")
        error.response = {"Error": {"Message": "Password too weak"}}
        client.admin_set_user_password = MagicMock(side_effect=error)  # gitleaks:ignore
        service = CognitoService(client=client, user_pool_id="pool-id", client_id="client-id")

        with pytest.raises(ValidationError):
            await service.admin_set_user_password("testuser", "weak")

    @pytest.mark.asyncio
    async def test_forgot_password_success(self) -> None:
        client, _ = _make_client_with_exceptions()
        client.forgot_password = MagicMock(
            return_value={"CodeDeliveryDetails": {}}
        )  # gitleaks:ignore
        service = CognitoService(client=client, user_pool_id="pool-id", client_id="client-id")

        result = await service.forgot_password("testuser")

        assert "CodeDeliveryDetails" in result

    @pytest.mark.asyncio
    async def test_confirm_forgot_password_code_mismatch(self) -> None:
        client, exc_classes = _make_client_with_exceptions()
        error = exc_classes["CodeMismatchException"]("Invalid code")
        error.response = {"Error": {"Message": "Invalid code"}}
        client.confirm_forgot_password = MagicMock(side_effect=error)  # gitleaks:ignore
        service = CognitoService(client=client, user_pool_id="pool-id", client_id="client-id")

        with pytest.raises(ValidationError):
            await service.confirm_forgot_password("testuser", "wrong-code", "NewPass1!")

    @pytest.mark.asyncio
    async def test_confirm_forgot_password_expired_code(self) -> None:
        client, exc_classes = _make_client_with_exceptions()
        error = exc_classes["ExpiredCodeException"]("Code expired")
        error.response = {"Error": {"Message": "Code expired"}}
        client.confirm_forgot_password = MagicMock(side_effect=error)  # gitleaks:ignore
        service = CognitoService(client=client, user_pool_id="pool-id", client_id="client-id")

        with pytest.raises(ValidationError):
            await service.confirm_forgot_password("testuser", "expired-code", "NewPass1!")

    @pytest.mark.asyncio
    async def test_change_password_success(self) -> None:
        client, _ = _make_client_with_exceptions()
        client.change_password = MagicMock(return_value={})  # gitleaks:ignore
        service = CognitoService(client=client, user_pool_id="pool-id", client_id="client-id")

        await service.change_password("access-token", "OldPass1!", "NewPass1!")


class TestRateLimiting:
    """Tests for rate limit handling."""

    @pytest.mark.asyncio
    async def test_too_many_requests_raises_rate_limit(self) -> None:
        client, exc_classes = _make_client_with_exceptions()
        error = exc_classes["TooManyRequestsException"]("Too many")
        error.response = {"Error": {"Message": "Too many"}}
        client.initiate_auth = MagicMock(side_effect=error)
        service = CognitoService(client=client, user_pool_id="pool-id", client_id="client-id")

        with pytest.raises(RateLimitError):
            await service.initiate_authentication("testuser", "password")

    @pytest.mark.asyncio
    async def test_limit_exceeded_raises_rate_limit(self) -> None:
        client, exc_classes = _make_client_with_exceptions()
        error = exc_classes["LimitExceededException"]("Limit exceeded")
        error.response = {"Error": {"Message": "Limit exceeded"}}
        client.initiate_auth = MagicMock(side_effect=error)
        service = CognitoService(client=client, user_pool_id="pool-id", client_id="client-id")

        with pytest.raises(RateLimitError):
            await service.initiate_authentication("testuser", "password")


class TestMfaOperations:
    """Tests for MFA-related Cognito operations."""

    @pytest.mark.asyncio
    async def test_associate_software_token_success(self) -> None:
        client, _ = _make_client_with_exceptions()
        client.associate_software_token = MagicMock(return_value={"SecretCode": "ABCD1234"})
        service = CognitoService(client=client, user_pool_id="pool-id", client_id="client-id")

        result = await service.associate_software_token("access-token")

        assert result["SecretCode"] == "ABCD1234"

    @pytest.mark.asyncio
    async def test_respond_to_authentication_challenge_success(self) -> None:
        client, _ = _make_client_with_exceptions()
        client.respond_to_auth_challenge = MagicMock(
            return_value={"AuthenticationResult": {"AccessToken": "new-token"}}
        )
        service = CognitoService(client=client, user_pool_id="pool-id", client_id="client-id")

        result = await service.respond_to_authentication_challenge(
            session="session-token",
            challenge_name="SOFTWARE_TOKEN_MFA",
            responses={"SOFTWARE_TOKEN_MFA_CODE": "123456"},
        )

        assert "AuthenticationResult" in result


class TestUnexpectedErrors:
    """Tests for unexpected error handling."""

    @pytest.mark.asyncio
    async def test_unexpected_error_raises_app_error(self) -> None:
        client, _ = _make_client_with_exceptions()
        client.admin_delete_user = MagicMock(side_effect=RuntimeError("Unexpected"))
        service = CognitoService(client=client, user_pool_id="pool-id", client_id="client-id")

        with pytest.raises(AppError, match="Cognito operation failed"):
            await service.admin_delete_user("testuser")
