"""AWS Cognito service wrapper.

Wraps boto3 cognito-idp client calls with async support and
maps Cognito exceptions to App error types.
"""

from __future__ import annotations

import asyncio
from typing import Any, TypedDict, cast

from src.exceptions import (
    AuthenticationError,
    ConflictError,
    NotFoundError,
    RateLimitError,
    AppError,
    ValidationError,
)
from src.logging import get_logger
from src.user_management.error_codes import (
    AUTH_MFA_INVALID,
    AUTH_PASSWORD_WEAK,
    AUTH_RESET_CODE_EXPIRED,
    AUTH_RESET_CODE_INVALID,
)

_boto3: Any = None
try:
    import boto3 as _boto3
except ImportError as error:
    raise ImportError(
        "boto3 is required for Cognito operations. Install with: pip install boto3"
    ) from error

logger = get_logger(__name__)

# Cognito error code to App exception mapping
_COGNITO_ERROR_MAP: dict[str, tuple[type[AppError], str | None]] = {
    "UserNotFoundException": (NotFoundError, "USER_NOT_FOUND"),
    "NotAuthorizedException": (AuthenticationError, "INVALID_CREDENTIALS"),
    "InvalidPasswordException": (ValidationError, AUTH_PASSWORD_WEAK),
    "UsernameExistsException": (ConflictError, "USER_USERNAME_EXISTS"),
    "TooManyRequestsException": (RateLimitError, "AUTH_ACCOUNT_LOCKED"),
    "LimitExceededException": (RateLimitError, "RATE_LIMIT_EXCEEDED"),
    "CodeMismatchException": (ValidationError, AUTH_RESET_CODE_INVALID),
    "ExpiredCodeException": (ValidationError, AUTH_RESET_CODE_EXPIRED),
    "InvalidParameterException": (ValidationError, None),
    "EnableSoftwareTokenMFAException": (ValidationError, AUTH_MFA_INVALID),
    "CodeDeliveryFailureException": (AppError, None),
}


class CognitoAuthResult(TypedDict, total=False):
    """Cognito authentication response structure.

    All fields are optional because the same type represents both challenge
    responses (ChallengeName + Session) and success responses
    (AuthenticationResult).
    """

    ChallengeName: str
    Session: str
    AuthenticationResult: dict[str, str]
    ChallengeParameters: dict[str, str]


class CognitoService:
    """Wrapper around AWS Cognito Identity Provider API."""

    def __init__(
        self,
        client: Any = None,  # Any: boto3 client lacks type stubs for cognito-idp
        user_pool_id: str = "",
        client_id: str = "",
    ) -> None:
        """Initialize Cognito service.

        Args:
            client: Optional boto3 cognito-idp client (for testing).
            user_pool_id: Cognito User Pool ID.
            client_id: Cognito App Client ID.
        """
        self.client = client or _boto3.client("cognito-idp")
        self.user_pool_id = user_pool_id
        self.client_id = client_id

    async def initiate_authentication(
        self,
        username: str,
        password: str,
    ) -> CognitoAuthResult:
        """Initiate authentication with username/password.

        Args:
            username: The username.
            password: The password.

        Returns:
            Cognito auth result with tokens or challenge.
        """
        return cast(
            CognitoAuthResult,
            await self._call_cognito(
                "initiate_auth",
                AuthFlow="USER_PASSWORD_AUTH",
                AuthParameters={"USERNAME": username, "PASSWORD": password},  # gitleaks:ignore
                ClientId=self.client_id,
            ),
        )

    async def respond_to_authentication_challenge(
        self,
        session: str,
        challenge_name: str,
        responses: dict[str, str],
    ) -> CognitoAuthResult:
        """Respond to an authentication challenge (MFA, new password, etc.).

        Args:
            session: Challenge session string from Cognito.
            challenge_name: The challenge type.
            responses: Challenge response parameters.

        Returns:
            Cognito auth result.
        """
        return cast(
            CognitoAuthResult,
            await self._call_cognito(
                "respond_to_auth_challenge",
                ClientId=self.client_id,
                ChallengeName=challenge_name,
                Session=session,
                ChallengeResponses=responses,
            ),
        )

    async def initiate_refresh(
        self,
        refresh_token: str,
    ) -> CognitoAuthResult:
        """Refresh tokens via Cognito REFRESH_TOKEN_AUTH flow.

        Args:
            refresh_token: The Cognito refresh token.

        Returns:
            Cognito auth result with new ID and access tokens.
        """
        return cast(
            CognitoAuthResult,
            await self._call_cognito(
                "initiate_auth",
                AuthFlow="REFRESH_TOKEN_AUTH",
                AuthParameters={"REFRESH_TOKEN": refresh_token},
                ClientId=self.client_id,
            ),
        )

    async def admin_user_global_sign_out(self, username: str) -> None:
        """Revoke all Cognito sessions for a user.

        Args:
            username: The Cognito username to sign out globally.
        """
        await self._call_cognito(
            "admin_user_global_sign_out",
            UserPoolId=self.user_pool_id,
            Username=username,
        )

    async def revoke_token(self, token: str) -> None:
        """Revoke a specific Cognito refresh token.

        Args:
            token: The refresh token to revoke.
        """
        await self._call_cognito(
            "revoke_token",
            Token=token,
            ClientId=self.client_id,
        )

    async def admin_create_user(
        self,
        username: str,
        email: str,
        temporary_password: str,
    ) -> dict[str, Any]:
        """Create a new Cognito user (admin action).

        The user pool is configured with email as the username, so the email
        is always used as the Cognito Username regardless of the username param.

        Args:
            username: Application username (stored in DB, not used for Cognito).
            email: Email for the new user (used as Cognito Username).
            temporary_password: Temporary password.

        Returns:
            Cognito user creation result.
        """
        return await self._call_cognito(
            "admin_create_user",
            UserPoolId=self.user_pool_id,
            Username=email,
            UserAttributes=[
                {"Name": "email", "Value": email},
                {"Name": "email_verified", "Value": "true"},
            ],
            TemporaryPassword=temporary_password,  # gitleaks:ignore
            MessageAction="SUPPRESS",
        )

    async def admin_delete_user(self, username: str) -> None:
        """Delete a Cognito user (admin action).

        Args:
            username: Username to delete.
        """
        await self._call_cognito(
            "admin_delete_user",
            UserPoolId=self.user_pool_id,
            Username=username,
        )

    async def admin_set_user_password(
        self,
        username: str,
        password: str,
        *,
        permanent: bool = True,
    ) -> None:
        """Set a user's password (admin action).

        Args:
            username: Username.
            password: New password.
            permanent: Whether the password is permanent.
        """
        await self._call_cognito(
            "admin_set_user_password",
            UserPoolId=self.user_pool_id,
            Username=username,
            Password=password,  # gitleaks:ignore
            Permanent=permanent,
        )

    async def forgot_password(self, username: str) -> dict[str, Any]:
        """Initiate forgot password flow.

        Args:
            username: Username requesting password reset.

        Returns:
            Code delivery details.
        """
        return await self._call_cognito(
            "forgot_password",
            ClientId=self.client_id,
            Username=username,
        )

    async def confirm_forgot_password(
        self,
        username: str,
        code: str,
        new_password: str,
    ) -> None:
        """Confirm forgot password with verification code.

        Args:
            username: Username.
            code: Verification code.
            new_password: New password.
        """
        await self._call_cognito(
            "confirm_forgot_password",
            ClientId=self.client_id,
            Username=username,
            ConfirmationCode=code,
            Password=new_password,  # gitleaks:ignore
        )

    async def change_password(
        self,
        access_token: str,
        old_password: str,
        new_password: str,
    ) -> None:
        """Change password for authenticated user.

        Args:
            access_token: User's current access token.
            old_password: Current password.
            new_password: New password.
        """
        await self._call_cognito(
            "change_password",
            AccessToken=access_token,
            PreviousPassword=old_password,  # gitleaks:ignore
            ProposedPassword=new_password,  # gitleaks:ignore
        )

    async def associate_software_token(
        self,
        access_token: str,
    ) -> dict[str, Any]:
        """Associate a TOTP software token for MFA setup.

        Args:
            access_token: User's access token.

        Returns:
            Secret code for TOTP setup.
        """
        return await self._call_cognito(
            "associate_software_token",
            AccessToken=access_token,
        )

    async def verify_user_attribute(
        self,
        access_token: str,
        code: str,
    ) -> None:
        """Verify a user attribute (e.g. email or phone).

        Args:
            access_token: User's access token.
            code: Verification code.
        """
        await self._call_cognito(
            "verify_user_attribute",
            AccessToken=access_token,
            AttributeName="phone_number",
            Code=code,
        )

    async def _call_cognito(
        self,
        method_name: str,
        **kwargs: Any,  # Any: boto3 Cognito methods have varying signatures
    ) -> dict[str, Any]:
        """Execute a Cognito API call via asyncio thread pool.

        Args:
            method_name: Cognito client method name.
            **kwargs: Arguments to pass to the method.

        Returns:
            Response from Cognito.

        Raises:
            AppError: Mapped from Cognito exceptions.
        """
        method = getattr(self.client, method_name)
        try:
            return await asyncio.to_thread(method, **kwargs)
        except self.client.exceptions.UserNotFoundException as error:
            raise _map_cognito_error("UserNotFoundException", error) from error
        except self.client.exceptions.NotAuthorizedException as error:
            raise _map_cognito_error("NotAuthorizedException", error) from error
        except self.client.exceptions.InvalidPasswordException as error:
            raise _map_cognito_error("InvalidPasswordException", error) from error
        except self.client.exceptions.UsernameExistsException as error:
            raise _map_cognito_error("UsernameExistsException", error) from error
        except self.client.exceptions.TooManyRequestsException as error:
            raise _map_cognito_error("TooManyRequestsException", error) from error
        except self.client.exceptions.LimitExceededException as error:
            raise _map_cognito_error("LimitExceededException", error) from error
        except self.client.exceptions.CodeMismatchException as error:
            raise _map_cognito_error("CodeMismatchException", error) from error
        except self.client.exceptions.ExpiredCodeException as error:
            raise _map_cognito_error("ExpiredCodeException", error) from error
        except Exception as error:
            logger.exception(
                "Unexpected Cognito error",
                extra={"method": method_name},
            )
            raise AppError(
                f"Cognito operation failed: {error}",
                error_code="INTERNAL_ERROR",
            ) from error


def _map_cognito_error(
    error_code: str,
    error: Exception,
) -> AppError:
    """Map a Cognito exception to a App exception.

    Args:
        error_code: Cognito error code string.
        error: The original Cognito exception.

    Returns:
        Appropriate AppError subclass.
    """
    exception_tuple = _COGNITO_ERROR_MAP.get(error_code, (AppError, None))
    exception_class = exception_tuple[0]
    sf_error_code = exception_tuple[1]

    message = _extract_cognito_message(error)
    return exception_class(message, error_code=sf_error_code)


def _extract_cognito_message(error: Exception) -> str:
    """Extract a human-readable message from a Cognito exception.

    Args:
        error: The Cognito exception.

    Returns:
        Error message string.
    """
    response: dict[str, Any] = getattr(error, "response", {})
    error_body: dict[str, str] = response.get("Error", {})
    return error_body.get("Message", str(error))
