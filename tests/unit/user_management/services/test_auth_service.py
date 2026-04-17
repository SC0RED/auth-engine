"""Tests for auth service."""

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from src.exceptions import (
    AuthenticationError,
    NotFoundError,
    ValidationError,
)
from src.user_management.error_codes import (
    AUTH_INVITATION_EXPIRED,
    AUTH_INVITATION_INVALID,
    AUTH_ORG_SUSPENDED,
    AUTH_USER_DEACTIVATED,
    AUTH_USER_INVITED,
)
from src.user_management.services.auth_service import AuthService


@pytest.fixture(autouse=True)
def _mock_event_publisher():
    with patch("src.user_management.services.auth_service.publish_event") as mock:
        yield mock


def _make_cognito_auth_result(
    id_token="cognito-id-token-123",
    refresh_token="cognito-refresh-token-456",
):
    return {
        "AuthenticationResult": {
            "IdToken": id_token,
            "AccessToken": "cognito-access-token",
            "RefreshToken": refresh_token,
        },
    }


def _make_user(
    status="active",
    *,
    is_active=True,
    org_active=True,
    auth_provider="native",
):
    user = MagicMock()
    user.id = uuid4()
    user.username = "testuser"
    user.email = "test@example.com"
    user.cognito_sub = "cognito-sub-123"
    user.organization_id = uuid4()
    user.role_id = uuid4()
    user.is_internal = False
    user.authentication_provider = auth_provider
    user.facility_access = []
    user.status = status
    user.is_active = is_active
    user.force_password_change = False
    user.last_login_at = None
    user.invitation_token = None
    user.invitation_expires_at = None

    org = MagicMock()
    org.is_active = org_active
    user.organization = org

    role = MagicMock()
    role.id = user.role_id
    user.role = role

    return user


def _make_session(user=None):
    session = AsyncMock()

    if user:
        mock_result = MagicMock()
        unique_result = MagicMock()
        unique_result.scalar_one_or_none.return_value = user
        mock_result.unique.return_value = unique_result
        session.execute = AsyncMock(return_value=mock_result)

    return session


def _make_cognito():
    cognito = AsyncMock()
    cognito.initiate_authentication = AsyncMock(return_value=_make_cognito_auth_result())
    cognito.initiate_refresh = AsyncMock(
        return_value=_make_cognito_auth_result(id_token="refreshed-id-token")
    )
    cognito.revoke_token = AsyncMock()
    cognito.admin_user_global_sign_out = AsyncMock()
    cognito.respond_to_authentication_challenge = AsyncMock(
        return_value=_make_cognito_auth_result()
    )
    return cognito


def _make_service(user=None):
    session = _make_session(user)
    cognito = _make_cognito()
    return AuthService(cognito=cognito, session=session), cognito, session


class TestLogin:
    """Tests for login flow."""

    @pytest.mark.asyncio
    async def test_login_active_user_succeeds(self) -> None:
        user = _make_user()
        service, cognito, _ = _make_service(user)

        response, refresh = await service.login("testuser", "password123")

        assert response.access_token == "cognito-id-token-123"
        assert response.token_type == "Bearer"
        assert response.expires_in == 3600
        assert refresh == "cognito-refresh-token-456"
        cognito.initiate_authentication.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_login_publishes_login_success_event(self, _mock_event_publisher) -> None:
        user = _make_user()
        service, _, _ = _make_service(user)

        await service.login("testuser", "password123")

        _mock_event_publisher.assert_called_with(
            "LoginSuccess",
            payload={
                "user_id": str(user.id),
                "organization_id": str(user.organization_id),
            },
        )

    @pytest.mark.asyncio
    async def test_login_invited_user_raises_validation_error(self) -> None:
        user = _make_user(status="invited")
        service, _, _ = _make_service(user)

        with pytest.raises(ValidationError) as exc_info:
            await service.login("testuser", "password123")

        assert exc_info.value.error_code == AUTH_USER_INVITED

    @pytest.mark.asyncio
    async def test_login_deactivated_user_raises_auth_error(self) -> None:
        user = _make_user(status="deactivated", is_active=False)
        service, _, _ = _make_service(user)

        with pytest.raises(AuthenticationError) as exc_info:
            await service.login("testuser", "password123")

        assert exc_info.value.error_code == AUTH_USER_DEACTIVATED

    @pytest.mark.asyncio
    async def test_login_suspended_org_raises_auth_error(self) -> None:
        user = _make_user(org_active=False)
        service, _, _ = _make_service(user)

        with pytest.raises(AuthenticationError) as exc_info:
            await service.login("testuser", "password123")

        assert exc_info.value.error_code == AUTH_ORG_SUSPENDED

    @pytest.mark.asyncio
    async def test_login_user_not_found_raises_auth_error(self) -> None:
        service, _, session = _make_service()
        mock_result = MagicMock()
        unique_result = MagicMock()
        unique_result.scalar_one_or_none.return_value = None
        mock_result.unique.return_value = unique_result
        session.execute = AsyncMock(return_value=mock_result)

        with pytest.raises(AuthenticationError) as exc_info:
            await service.login("unknown", "password123")

        assert exc_info.value.error_code == "INVALID_CREDENTIALS"

    @pytest.mark.asyncio
    async def test_login_mfa_required_returns_challenge(self) -> None:
        user = _make_user()
        service, cognito, _ = _make_service(user)
        cognito.initiate_authentication = AsyncMock(
            return_value={
                "ChallengeName": "SOFTWARE_TOKEN_MFA",
                "Session": "mfa-session-token",
            }
        )

        response, refresh = await service.login("testuser", "password123")

        assert response.mfa_required is True
        assert response.mfa_session == "mfa-session-token"
        assert refresh is None

    @pytest.mark.asyncio
    async def test_login_force_password_change_returns_challenge(self) -> None:
        user = _make_user()
        service, cognito, _ = _make_service(user)
        cognito.initiate_authentication = AsyncMock(
            return_value={
                "ChallengeName": "NEW_PASSWORD_REQUIRED",
                "Session": "change-session",
            }
        )

        response, refresh = await service.login("testuser", "password123")

        assert response.force_password_change is True
        assert refresh is None

    @pytest.mark.asyncio
    async def test_login_unknown_challenge_returns_session(self) -> None:
        user = _make_user()
        service, cognito, _ = _make_service(user)
        cognito.initiate_authentication = AsyncMock(
            return_value={
                "ChallengeName": "CUSTOM_CHALLENGE",
                "Session": "custom-session",
            }
        )

        response, refresh = await service.login("testuser", "password123")

        assert response.mfa_session == "custom-session"
        assert response.mfa_required is False
        assert response.force_password_change is False
        assert refresh is None


class TestRefresh:
    """Tests for token refresh flow."""

    @pytest.mark.asyncio
    async def test_refresh_succeeds_with_valid_token(self) -> None:
        service, cognito, _ = _make_service()

        response, returned_refresh = await service.refresh("cognito-refresh-token")

        assert response.access_token == "refreshed-id-token"
        assert response.expires_in == 3600
        assert returned_refresh == "cognito-refresh-token"
        cognito.initiate_refresh.assert_awaited_once_with("cognito-refresh-token")

    @pytest.mark.asyncio
    async def test_refresh_returns_same_refresh_token(self) -> None:
        service, _, _ = _make_service()

        _response, returned_refresh = await service.refresh("my-refresh-token")

        assert returned_refresh == "my-refresh-token"


class TestLogout:
    """Tests for logout flow."""

    @pytest.mark.asyncio
    async def test_logout_revokes_cognito_token(self) -> None:
        user = _make_user()
        service, cognito, _ = _make_service(user)

        await service.logout(user.id, "cognito-refresh-token")

        cognito.revoke_token.assert_awaited_once_with("cognito-refresh-token")

    @pytest.mark.asyncio
    async def test_logout_publishes_user_logout_event(self, _mock_event_publisher) -> None:
        user = _make_user()
        service, _, _ = _make_service(user)

        await service.logout(user.id, "cognito-refresh-token")

        _mock_event_publisher.assert_called_with(
            "UserLogout",
            payload={"user_id": str(user.id)},
        )

    @pytest.mark.asyncio
    async def test_logout_without_token_skips_revocation(self) -> None:
        service, cognito, _ = _make_service()

        await service.logout(uuid4(), None)

        cognito.revoke_token.assert_not_awaited()


class TestForgotPassword:
    """Tests for forgot password flow."""

    @pytest.mark.asyncio
    async def test_forgot_password_sends_code(self) -> None:
        user = _make_user()
        service, cognito, session = _make_service()

        mock_result = MagicMock()
        unique_result = MagicMock()
        unique_result.scalar_one_or_none.return_value = user
        mock_result.unique.return_value = unique_result
        session.execute = AsyncMock(return_value=mock_result)

        await service.forgot_password("test@example.com")

        cognito.forgot_password.assert_awaited_once_with(user.username)

    @pytest.mark.asyncio
    async def test_forgot_password_unknown_email_is_silent(self) -> None:
        service, cognito, session = _make_service()

        mock_result = MagicMock()
        unique_result = MagicMock()
        unique_result.scalar_one_or_none.return_value = None
        mock_result.unique.return_value = unique_result
        session.execute = AsyncMock(return_value=mock_result)

        await service.forgot_password("unknown@example.com")

        cognito.forgot_password.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_forgot_password_sso_user_raises_error(self) -> None:
        user = _make_user(auth_provider="sso")
        service, _, session = _make_service()

        mock_result = MagicMock()
        unique_result = MagicMock()
        unique_result.scalar_one_or_none.return_value = user
        mock_result.unique.return_value = unique_result
        session.execute = AsyncMock(return_value=mock_result)

        with pytest.raises(ValidationError, match="SSO"):
            await service.forgot_password("test@example.com")


class TestResetPassword:
    """Tests for password reset flow."""

    @pytest.mark.asyncio
    async def test_reset_password_success(self) -> None:
        user = _make_user()
        service, cognito, session = _make_service()

        mock_result = MagicMock()
        unique_result = MagicMock()
        unique_result.scalar_one_or_none.return_value = user
        mock_result.unique.return_value = unique_result
        session.execute = AsyncMock(return_value=mock_result)

        await service.reset_password("test@example.com", "123456", "NewPass1!")

        cognito.confirm_forgot_password.assert_awaited_once()
        cognito.admin_user_global_sign_out.assert_awaited_once_with(username=user.username)

    @pytest.mark.asyncio
    async def test_reset_password_user_not_found_raises_error(self) -> None:
        service, _, session = _make_service()

        mock_result = MagicMock()
        unique_result = MagicMock()
        unique_result.scalar_one_or_none.return_value = None
        mock_result.unique.return_value = unique_result
        session.execute = AsyncMock(return_value=mock_result)

        with pytest.raises(NotFoundError):
            await service.reset_password("unknown@example.com", "code", "pass")


class TestAcceptInvitation:
    """Tests for invitation acceptance flow."""

    @pytest.mark.asyncio
    async def test_accept_invitation_success(self) -> None:
        user = _make_user(status="invited")
        service, cognito, session = _make_service()

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = user
        session.execute = AsyncMock(return_value=mock_result)

        user.invitation_token = "valid-token"
        user.invitation_expires_at = datetime.now(UTC) + timedelta(days=1)

        response, refresh = await service.accept_invitation("valid-token", "NewPass1!")

        assert user.status == "active"
        assert user.is_active is True
        assert user.invitation_token is None
        cognito.admin_set_user_password.assert_awaited_once()
        cognito.initiate_authentication.assert_awaited_once()
        assert response.access_token == "cognito-id-token-123"
        assert refresh == "cognito-refresh-token-456"

    @pytest.mark.asyncio
    async def test_accept_invitation_invalid_token_raises_error(self) -> None:
        service, _, session = _make_service()

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        session.execute = AsyncMock(return_value=mock_result)

        with pytest.raises(ValidationError) as exc_info:
            await service.accept_invitation("invalid-token", "Pass1!")

        assert exc_info.value.error_code == AUTH_INVITATION_INVALID

    @pytest.mark.asyncio
    async def test_accept_invitation_expired_raises_error(self) -> None:
        user = _make_user(status="invited")
        user.invitation_token = "expired-token"
        user.invitation_expires_at = datetime.now(UTC) - timedelta(days=1)
        service, _, session = _make_service()

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = user
        session.execute = AsyncMock(return_value=mock_result)

        with pytest.raises(ValidationError) as exc_info:
            await service.accept_invitation("expired-token", "Pass1!")

        assert exc_info.value.error_code == AUTH_INVITATION_EXPIRED


class TestChangePassword:
    """Tests for password change flow."""

    @pytest.mark.asyncio
    async def test_change_password_success(self) -> None:
        user = _make_user()
        service, cognito, _ = _make_service(user)

        await service.change_password(user, "OldPass1!", "NewPass1!")

        cognito.initiate_authentication.assert_awaited_once_with(
            username=user.username,
            password="OldPass1!",
        )
        cognito.admin_set_user_password.assert_awaited_once_with(
            username=user.username,
            password="NewPass1!",
            permanent=True,
        )
        cognito.admin_user_global_sign_out.assert_awaited_once_with(
            username=user.username,
        )


class TestChangePasswordFirstLogin:
    """Tests for first-login password change flow."""

    @pytest.mark.asyncio
    async def test_change_password_first_login_success(self) -> None:
        user = _make_user()
        service, cognito, _ = _make_service(user)
        cognito.initiate_authentication = AsyncMock(
            return_value={
                "ChallengeName": "NEW_PASSWORD_REQUIRED",
                "Session": "change-session-token",
            }
        )
        cognito.respond_to_authentication_challenge = AsyncMock(
            return_value=_make_cognito_auth_result(id_token="first-login-token")
        )

        response, refresh = await service.change_password_first_login(
            "testuser", "TempPass!", "NewPass1!"
        )

        assert response.access_token == "first-login-token"
        assert refresh == "cognito-refresh-token-456"
        assert user.force_password_change is False
        cognito.respond_to_authentication_challenge.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_change_password_first_login_not_required_raises_error(self) -> None:
        user = _make_user()
        service, cognito, _ = _make_service(user)
        cognito.initiate_authentication = AsyncMock(return_value=_make_cognito_auth_result())

        with pytest.raises(AuthenticationError, match="not required"):
            await service.change_password_first_login("testuser", "Pass!", "NewPass!")


class TestMfaFlow:
    """Tests for MFA setup and verification."""

    @pytest.mark.asyncio
    async def test_setup_mfa_totp_returns_secret(self) -> None:
        user = _make_user()
        service, cognito, _ = _make_service(user)
        cognito.associate_software_token = AsyncMock(return_value={"SecretCode": "ABCD1234"})

        result = await service.setup_mfa(user, "TOTP", current_password="password123")

        cognito.initiate_authentication.assert_awaited_once_with(
            username=user.username,
            password="password123",
        )
        cognito.associate_software_token.assert_awaited_once_with(
            access_token="cognito-access-token",
        )
        assert result.secret_key == "ABCD1234"

    @pytest.mark.asyncio
    async def test_verify_mfa_success(self) -> None:
        user = _make_user()
        service, cognito, session = _make_service(user)
        cognito.respond_to_authentication_challenge = AsyncMock(
            return_value={
                "AuthenticationResult": {
                    "IdToken": "mfa-id-token",
                    "AccessToken": "mfa-access-token",
                    "RefreshToken": "mfa-refresh-token",
                },
                "ChallengeParameters": {"USER_ID_FOR_SRP": "testuser"},
            }
        )

        mock_result = MagicMock()
        unique_result = MagicMock()
        unique_result.scalar_one_or_none.return_value = user
        mock_result.unique.return_value = unique_result
        session.execute = AsyncMock(return_value=mock_result)

        response, refresh = await service.verify_mfa("123456", "session-token")

        assert response.access_token == "mfa-id-token"
        assert refresh == "mfa-refresh-token"

    @pytest.mark.asyncio
    async def test_setup_mfa_sms_returns_message(self) -> None:
        user = _make_user()
        service, _, _ = _make_service(user)

        result = await service.setup_mfa(user, "SMS", current_password="password123")

        assert result.message == "SMS MFA setup initiated"

    @pytest.mark.asyncio
    async def test_verify_mfa_cognito_error_raises_validation_error(self) -> None:
        service, cognito, _ = _make_service()
        cognito.respond_to_authentication_challenge = AsyncMock(
            side_effect=ValidationError("Invalid MFA code from Cognito")
        )

        with pytest.raises(ValidationError, match="Invalid MFA"):
            await service.verify_mfa("bad-code", "session-token")

    @pytest.mark.asyncio
    async def test_verify_mfa_missing_username_raises_auth_error(self) -> None:
        service, cognito, _ = _make_service()
        cognito.respond_to_authentication_challenge = AsyncMock(
            return_value={"ChallengeParameters": {}}
        )

        with pytest.raises(AuthenticationError, match="MFA verification failed"):
            await service.verify_mfa("123456", "session-token")


class TestSsoFlow:
    """Tests for SSO authorization and callback."""

    @pytest.mark.asyncio
    async def test_sso_authorize_returns_url(self) -> None:
        service, _, _ = _make_service()

        with patch("src.user_management.services.auth_service.get_settings") as mock:
            settings = MagicMock()
            settings.cognito_domain = "auth.example.com"
            settings.cognito_app_client_id = "test-client-id"
            mock.return_value = settings

            url = await service.sso_authorize("saml")

        assert "auth.example.com" in url
        assert "test-client-id" in url

    @pytest.mark.asyncio
    async def test_sso_authorize_no_domain_raises_error(self) -> None:
        service, _, _ = _make_service()

        with patch("src.user_management.services.auth_service.get_settings") as mock:
            settings = MagicMock()
            settings.cognito_domain = ""
            mock.return_value = settings

            with pytest.raises(ValidationError):
                await service.sso_authorize("saml")

    @pytest.mark.asyncio
    async def test_sso_callback_missing_code_raises_error(self) -> None:
        service, _, _ = _make_service()

        with pytest.raises(ValidationError):
            await service.sso_callback(None, None, None)

    @pytest.mark.asyncio
    async def test_sso_callback_with_code_raises_not_implemented(self) -> None:
        service, _, _ = _make_service()

        with pytest.raises(ValidationError, match="not yet implemented"):
            await service.sso_callback("auth-code", "state", None)
