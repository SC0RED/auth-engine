"""E2E tests for real AWS Cognito operations.

Tests exercise the real CognitoService against the dev Cognito User Pool.
All test users are prefixed with e2e-{uuid} and cleaned up by the
session-scoped finalizer in conftest.py.
"""

import uuid

import pytest
from botocore.exceptions import ClientError

from src.exceptions import AuthenticationError
from src.user_management.services.cognito_service import CognitoService

pytestmark = pytest.mark.e2e


@pytest.fixture()
def cognito_service(
    e2e_cognito_user_pool_id: str,
    e2e_cognito_app_client_id: str,
):
    """Create a CognitoService connected to the real dev User Pool."""
    return CognitoService(
        user_pool_id=e2e_cognito_user_pool_id,
        client_id=e2e_cognito_app_client_id,
    )


class TestCognitoUserLifecycle:
    """Test Cognito user create/delete lifecycle."""

    async def test_create_and_delete_cognito_user(
        self,
        cognito_service: CognitoService,
        e2e_cognito_user_pool_id: str,
        cognito_client,
    ):
        """Create a user via admin API, verify it exists, then delete."""
        # Cognito user pool requires email-format usernames
        email = f"e2e-{uuid.uuid4()}@development.app.io"
        username = email
        temporary_password = "E2eTemp!Pass789"

        # Cognito may assign a different Username than the one provided
        # (e.g. UUID when user pool uses email as username alias).
        created_username = None
        try:
            result = await cognito_service.admin_create_user(
                username=username,
                email=email,
                temporary_password=temporary_password,
            )

            assert "User" in result
            created_username = result["User"]["Username"]

        finally:
            # Delete by whichever username Cognito actually assigned
            delete_username = created_username or username
            await cognito_service.admin_delete_user(username=delete_username)

            # Verify user is gone — Cognito raises ClientError for missing users
            with pytest.raises(ClientError):
                cognito_client.admin_get_user(
                    UserPoolId=e2e_cognito_user_pool_id,
                    Username=delete_username,
                )

    async def test_set_user_password(
        self,
        cognito_service: CognitoService,
        create_cognito_test_user,
    ):
        """Set a permanent password on a newly created user."""
        username, _email = create_cognito_test_user()

        # Should not raise
        await cognito_service.admin_set_user_password(
            username=username,
            password="E2ePermanent!Pass456",
            permanent=True,
        )


class TestCognitoAuthentication:
    """Test Cognito authentication flows."""

    async def test_authentication_flow(
        self,
        cognito_service: CognitoService,
        create_cognito_test_user,
    ):
        """Full auth flow: create user, set password, authenticate."""
        username, _email = create_cognito_test_user()
        password = "E2eAuth!Flow789"

        # Set permanent password (skips FORCE_CHANGE_PASSWORD challenge)
        await cognito_service.admin_set_user_password(
            username=username,
            password=password,
            permanent=True,
        )

        # Authenticate
        result = await cognito_service.initiate_authentication(
            username=username,
            password=password,
        )

        # Should get tokens (no challenge since password is permanent)
        assert "AuthenticationResult" in result
        auth_result = result["AuthenticationResult"]
        assert "AccessToken" in auth_result
        assert "IdToken" in auth_result
        assert "RefreshToken" in auth_result

    async def test_invalid_credentials_returns_auth_error(
        self,
        cognito_service: CognitoService,
        create_cognito_test_user,
    ):
        """Wrong password should raise AuthenticationError."""
        username, _email = create_cognito_test_user()

        # Set permanent password
        await cognito_service.admin_set_user_password(
            username=username,
            password="E2eCorrect!Pass123",
            permanent=True,
        )

        # Try with wrong password
        with pytest.raises(AuthenticationError):
            await cognito_service.initiate_authentication(
                username=username,
                password="WrongPassword!123",
            )
