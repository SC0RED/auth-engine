"""Tests for auth router endpoints."""

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from src.auth.dependencies import get_current_user
from src.auth.models import UserClaims
from src.core.database.session import get_session
from src.exceptions import AppError
from src.user_management.api.auth.router import (
    _build_authentication_service,
    _load_database_user,
    router,
)
from src.user_management.schemas.auth import LoginResponse, MfaSetupResponse, RefreshResponse


def _mock_user_claims():
    return UserClaims(
        sub="cognito-sub-123",
        email="test@example.com",
        cognito_username="testuser",
        user_id=uuid4(),
        organization_id=uuid4(),
        role_id=uuid4(),
    )


@pytest.fixture
def create_app():
    test_app = FastAPI()

    async def _mock_session():
        yield AsyncMock()

    test_app.dependency_overrides[get_session] = _mock_session
    test_app.dependency_overrides[get_current_user] = _mock_user_claims
    test_app.include_router(router)

    @test_app.exception_handler(AppError)
    async def _handle_app_error(request, exc):
        return JSONResponse(
            status_code=exc.http_status,
            content=exc.to_dict(),
        )

    return test_app


@pytest.fixture
def create_client(create_app):
    return TestClient(create_app)


def _mock_auth_service():
    service = AsyncMock()
    service.login = AsyncMock(
        return_value=(
            LoginResponse(
                access_token="test-access-token",
                token_type="Bearer",
                expires_in=3600,
            ),
            "test-refresh-token",
        )
    )
    service.refresh = AsyncMock(
        return_value=(
            RefreshResponse(access_token="new-access-token", expires_in=3600),
            "same-refresh-token",
        )
    )
    service.logout = AsyncMock()
    service.forgot_password = AsyncMock()  # gitleaks:ignore
    service.reset_password = AsyncMock()  # gitleaks:ignore
    service.accept_invitation = AsyncMock(
        return_value=(
            LoginResponse(access_token="invite-token", expires_in=3600),
            "invite-refresh",
        )
    )
    service.setup_mfa = AsyncMock(
        return_value=MfaSetupResponse(secret_key="SECRET", message="Setup complete")
    )
    service.verify_mfa = AsyncMock(
        return_value=(
            LoginResponse(access_token="mfa-token", expires_in=3600),
            "mfa-refresh",
        )
    )
    service.change_password = AsyncMock()  # gitleaks:ignore
    service.change_password_first_login = AsyncMock(
        return_value=(
            LoginResponse(access_token="new-token", expires_in=3600),
            "new-refresh",
        )
    )
    service.sso_authorize = AsyncMock(return_value="https://sso.example.com/auth")
    service.sso_callback = AsyncMock(
        return_value=(
            LoginResponse(access_token="sso-token", expires_in=3600),
            "sso-refresh",
        )
    )
    return service


class TestLoginEndpoint:
    """Tests for POST /auth/login."""

    def test_login_success_returns_tokens(self, create_client) -> None:
        with patch(
            "src.user_management.api.auth.router._build_authentication_service"
        ) as mock_build:
            mock_build.return_value = _mock_auth_service()

            response = create_client.post(
                "/auth/login",
                json={"username": "testuser", "password": "password123"},
            )

        assert response.status_code == 200
        data = response.json()["data"]
        assert data["access_token"] == "test-access-token"
        assert data["token_type"] == "Bearer"

    def test_login_sets_refresh_cookie(self, create_client) -> None:
        with patch(
            "src.user_management.api.auth.router._build_authentication_service"
        ) as mock_build:
            mock_build.return_value = _mock_auth_service()

            response = create_client.post(
                "/auth/login",
                json={"username": "testuser", "password": "password123"},
            )

        assert "refresh_token" in response.cookies

    def test_login_missing_username_returns_422(self, create_client) -> None:
        response = create_client.post(
            "/auth/login",
            json={"password": "password123"},
        )

        assert response.status_code == 422

    def test_login_no_refresh_token_skips_cookie(self, create_client) -> None:
        mock_service = _mock_auth_service()
        mock_service.login = AsyncMock(
            return_value=(
                LoginResponse(
                    access_token="test-token",
                    mfa_required=True,
                    mfa_session="session-123",
                ),
                None,
            )
        )
        with patch(
            "src.user_management.api.auth.router._build_authentication_service"
        ) as mock_build:
            mock_build.return_value = mock_service

            response = create_client.post(
                "/auth/login",
                json={"username": "testuser", "password": "password123"},
            )

        assert response.status_code == 200
        assert "refresh_token" not in response.cookies

    def test_login_missing_password_returns_422(self, create_client) -> None:
        response = create_client.post(
            "/auth/login",
            json={"username": "testuser"},
        )

        assert response.status_code == 422


class TestRefreshEndpoint:
    """Tests for POST /auth/refresh."""

    def test_refresh_success(self, create_client) -> None:
        with patch(
            "src.user_management.api.auth.router._build_authentication_service"
        ) as mock_build:
            mock_build.return_value = _mock_auth_service()

            response = create_client.post(
                "/auth/refresh",
                cookies={"refresh_token": "valid-refresh-token"},
            )

        assert response.status_code == 200
        data = response.json()["data"]
        assert data["access_token"] == "new-access-token"

    def test_refresh_without_cookie_returns_401(self, create_client) -> None:
        response = create_client.post("/auth/refresh")

        assert response.status_code == 401


class TestForgotPasswordEndpoint:
    """Tests for POST /auth/password/reset-request."""

    def test_forgot_password_returns_generic_message(self, create_client) -> None:
        with patch(
            "src.user_management.api.auth.router._build_authentication_service"
        ) as mock_build:
            mock_build.return_value = _mock_auth_service()

            response = create_client.post(
                "/auth/password/reset-request",
                json={"email": "test@example.com"},
            )

        assert response.status_code == 200
        assert "reset code" in response.json()["data"]["message"]

    def test_forgot_password_missing_email_returns_422(self, create_client) -> None:
        response = create_client.post("/auth/password/reset-request", json={})

        assert response.status_code == 422


class TestResetPasswordEndpoint:
    """Tests for POST /auth/password/reset."""

    def test_reset_password_success(self, create_client) -> None:
        with patch(
            "src.user_management.api.auth.router._build_authentication_service"
        ) as mock_build:
            mock_build.return_value = _mock_auth_service()

            response = create_client.post(
                "/auth/password/reset",
                json={
                    "email": "test@example.com",
                    "reset_code": "123456",
                    "new_password": "NewPass123!",
                },
            )

        assert response.status_code == 200


class TestInvitationEndpoint:
    """Tests for POST /auth/invitation/accept/{token}."""

    def test_accept_invitation_success(self, create_client) -> None:
        with patch(
            "src.user_management.api.auth.router._build_authentication_service"
        ) as mock_build:
            mock_build.return_value = _mock_auth_service()

            response = create_client.post(
                "/auth/invitation/accept/some-token",
                json={"password": "NewPass123!"},
            )

        assert response.status_code == 200
        data = response.json()["data"]
        assert data["access_token"] == "invite-token"


class TestMfaEndpoints:
    """Tests for MFA setup and verify endpoints."""

    def test_verify_mfa_success(self, create_client) -> None:
        with patch(
            "src.user_management.api.auth.router._build_authentication_service"
        ) as mock_build:
            mock_build.return_value = _mock_auth_service()

            response = create_client.post(
                "/auth/mfa/verify",
                json={"mfa_code": "123456", "mfa_session": "session-token"},
            )

        assert response.status_code == 200
        data = response.json()["data"]
        assert data["access_token"] == "mfa-token"


class TestSsoEndpoints:
    """Tests for SSO authorize and callback endpoints."""

    def test_sso_authorize_returns_url(self, create_client) -> None:
        with patch(
            "src.user_management.api.auth.router._build_authentication_service"
        ) as mock_build:
            mock_build.return_value = _mock_auth_service()

            response = create_client.get("/auth/sso/authorize?provider=saml")

        assert response.status_code == 200
        data = response.json()["data"]
        assert "redirect_url" in data

    def test_sso_callback_success(self, create_client) -> None:
        with patch(
            "src.user_management.api.auth.router._build_authentication_service"
        ) as mock_build:
            mock_build.return_value = _mock_auth_service()

            response = create_client.post(
                "/auth/sso/callback",
                json={"code": "auth-code", "state": "state-value"},
            )

        assert response.status_code == 200


class TestResponseEnvelope:
    """Tests for response envelope structure."""

    def test_response_has_data_and_meta(self, create_client) -> None:
        with patch(
            "src.user_management.api.auth.router._build_authentication_service"
        ) as mock_build:
            mock_build.return_value = _mock_auth_service()

            response = create_client.post(
                "/auth/login",
                json={"username": "testuser", "password": "password123"},
            )

        body = response.json()
        assert "data" in body
        assert "meta" in body
        assert "timestamp" in body["meta"]


class TestLogoutEndpoint:
    """Tests for POST /auth/logout."""

    def test_logout_success(self, create_client) -> None:
        with patch(
            "src.user_management.api.auth.router._build_authentication_service"
        ) as mock_build:
            mock_build.return_value = _mock_auth_service()

            response = create_client.post(
                "/auth/logout",
                cookies={"refresh_token": "some-token"},
            )

        assert response.status_code == 200
        assert "Logged out" in response.json()["data"]["message"]

    def test_logout_missing_user_id_returns_401(self, create_app, create_client) -> None:
        def _claims_without_user_id():
            return UserClaims(sub="cognito-sub-123")

        create_app.dependency_overrides[get_current_user] = _claims_without_user_id

        with patch(
            "src.user_management.api.auth.router._build_authentication_service"
        ) as mock_build:
            mock_build.return_value = _mock_auth_service()

            response = create_client.post("/auth/logout")

        assert response.status_code == 401


class TestChangePasswordEndpoint:
    """Tests for POST /auth/password/change."""

    def test_change_password_success(self, create_client) -> None:
        with patch(
            "src.user_management.api.auth.router._build_authentication_service"
        ) as mock_build:
            mock_build.return_value = _mock_auth_service()

            response = create_client.post(
                "/auth/password/change",
                json={
                    "current_password": "OldPass123!",
                    "new_password": "NewPass123!",
                },
            )

        assert response.status_code == 200
        assert "changed" in response.json()["data"]["message"]


class TestChangePasswordFirstLoginEndpoint:
    """Tests for POST /auth/password/change-first-login."""

    def test_change_password_first_login_success(self, create_client) -> None:
        with patch(
            "src.user_management.api.auth.router._build_authentication_service"
        ) as mock_build:
            mock_build.return_value = _mock_auth_service()

            response = create_client.post(
                "/auth/password/change-first-login",
                json={
                    "current_password": "TempPass123!",
                    "new_password": "NewPass123!",
                },
            )

        assert response.status_code == 200
        data = response.json()["data"]
        assert data["access_token"] == "new-token"

    def test_change_password_first_login_sets_cookie(self, create_client) -> None:
        with patch(
            "src.user_management.api.auth.router._build_authentication_service"
        ) as mock_build:
            mock_build.return_value = _mock_auth_service()

            response = create_client.post(
                "/auth/password/change-first-login",
                json={
                    "current_password": "TempPass123!",
                    "new_password": "NewPass123!",
                },
            )

        assert "refresh_token" in response.cookies


class TestSetupMfaEndpoint:
    """Tests for POST /auth/mfa/setup."""

    def test_setup_mfa_success(self, create_client) -> None:
        with patch(
            "src.user_management.api.auth.router._build_authentication_service"
        ) as mock_build:
            mock_build.return_value = _mock_auth_service()

            response = create_client.post(
                "/auth/mfa/setup",
                json={"mfa_type": "TOTP", "current_password": "password123"},
            )

        assert response.status_code == 200
        data = response.json()["data"]
        assert data["secret_key"] == "SECRET"


class TestChangePasswordNoUserId:
    """Test change password when user_id is missing from token."""

    def test_no_user_id_returns_401(self, create_app) -> None:
        def _claims_no_user_id():
            return UserClaims(
                sub="cognito-sub-123",
                email="test@example.com",
                cognito_username="testuser",
                user_id=None,
                organization_id=uuid4(),
                role_id=uuid4(),
            )

        create_app.dependency_overrides[get_current_user] = _claims_no_user_id
        client = TestClient(create_app)

        response = client.post(
            "/auth/password/change",
            json={"current_password": "OldPass!", "new_password": "NewPass!"},
        )

        assert response.status_code == 401


class TestSetupMfaNoUserId:
    """Test MFA setup when user_id is missing from token."""

    def test_no_user_id_returns_401(self, create_app) -> None:
        def _claims_no_user_id():
            return UserClaims(
                sub="cognito-sub-123",
                email="test@example.com",
                cognito_username="testuser",
                user_id=None,
                organization_id=uuid4(),
                role_id=uuid4(),
            )

        create_app.dependency_overrides[get_current_user] = _claims_no_user_id
        client = TestClient(create_app)

        response = client.post(
            "/auth/mfa/setup",
            json={"mfa_type": "TOTP", "current_password": "password123"},
        )

        assert response.status_code == 401


class TestLoadDatabaseUserNotFound:
    """Test _load_database_user when user not in DB."""

    @pytest.mark.asyncio
    async def test_user_not_found_raises_authentication_error(self) -> None:
        mock_session = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=mock_result)

        with pytest.raises(AppError, match="User not found"):
            await _load_database_user(uuid4(), mock_session)


class TestBuildAuthenticationService:
    """Tests for _build_authentication_service helper."""

    def test_builds_service_with_configured_dependencies(self) -> None:
        with (
            patch("src.user_management.api.auth.router.get_settings") as mock_settings,
            patch("src.user_management.api.auth.router.CognitoService") as mock_cognito_cls,
        ):
            settings = MagicMock()
            mock_settings.return_value = settings

            service = _build_authentication_service(AsyncMock())

        mock_cognito_cls.assert_called_once_with(
            user_pool_id=settings.cognito_user_pool_id,
            client_id=settings.cognito_app_client_id,
        )
        assert service is not None
