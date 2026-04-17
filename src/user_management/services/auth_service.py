"""Authentication business logic service.

Orchestrates Cognito and database queries to implement
the authentication flows defined in design doc Section 10.1.

Cognito manages the full token lifecycle — the backend returns
Cognito-issued ID tokens as access tokens and stores no JWTs locally.
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from src.config import get_settings
from src.core.events.publisher import publish_event
from src.exceptions import (
    AuthenticationError,
    NotFoundError,
    ValidationError,
)
from src.logging import get_logger
from src.user_management.error_codes import (
    AUTH_INVITATION_EXPIRED,
    AUTH_INVITATION_INVALID,
    AUTH_MFA_INVALID,
    AUTH_ORG_SUSPENDED,
    AUTH_SSO_CODE_INVALID,
    AUTH_SSO_DISABLED,
    AUTH_SSO_NATIVE_ONLY,
    AUTH_USER_DEACTIVATED,
    AUTH_USER_INVITED,
)
from src.user_management.events import catalog
from src.user_management.models.user import User
from src.user_management.schemas.auth import (
    LoginResponse,
    MfaSetupResponse,
    RefreshResponse,
)
from src.user_management.services.cognito_service import CognitoAuthResult, CognitoService

logger = get_logger(__name__)

COGNITO_ID_TOKEN_TTL_SECONDS = 3600


def _extract_tokens(cognito_result: CognitoAuthResult) -> tuple[str, str | None]:
    """Extract ID token and refresh token from a Cognito auth result.

    Fails fast if AuthenticationResult or IdToken is missing.

    Args:
        cognito_result: Cognito response after successful authentication.

    Returns:
        Tuple of (id_token, refresh_token_or_none).
    """
    authentication_result = cognito_result.get("AuthenticationResult")
    if authentication_result is None:
        raise AuthenticationError("Cognito response missing AuthenticationResult")
    id_token = authentication_result.get("IdToken")
    if id_token is None:
        raise AuthenticationError("Cognito response missing IdToken")
    return id_token, authentication_result.get("RefreshToken")


class AuthService:
    """Core authentication business logic."""

    def __init__(
        self,
        cognito: CognitoService,
        session: AsyncSession,
    ) -> None:
        """Initialize auth service.

        Args:
            cognito: Cognito service for identity operations.
            session: Database session.
        """
        self.cognito = cognito
        self.session = session

    async def login(
        self,
        username: str,
        password: str,
    ) -> tuple[LoginResponse, str | None]:
        """Authenticate a user and return tokens.

        Args:
            username: Username or email.
            password: User password.

        Returns:
            Tuple of (LoginResponse, refresh_token_value or None).

        Raises:
            AuthenticationError: Invalid credentials, user deactivated, org suspended.
            ValidationError: User in invited status.
        """
        try:
            user = self._require_user(
                await self._find_user_by_username_or_email(username),
            )
            self._validate_user_status(user)
            self._validate_organization_active(user)

            cognito_result = await self.cognito.initiate_authentication(
                username=username,
                password=password,
            )

            if "ChallengeName" in cognito_result:
                return self._handle_challenge(cognito_result), None

            return await self._complete_login(user, cognito_result)

        except (AuthenticationError, ValidationError) as error:
            publish_event(
                catalog.LOGIN_FAILED,
                payload={
                    "username": username,
                    "failure_reason": str(error),
                    "ip_address": None,
                    "user_agent": None,
                },
            )
            raise

    async def refresh(
        self,
        refresh_token_value: str,
    ) -> tuple[RefreshResponse, str]:
        """Refresh access token using a Cognito refresh token.

        Args:
            refresh_token_value: The Cognito refresh token from cookie.

        Returns:
            Tuple of (RefreshResponse, same_refresh_token_value).
        """
        cognito_result = await self.cognito.initiate_refresh(refresh_token_value)
        id_token, _ = _extract_tokens(cognito_result)

        return (
            RefreshResponse(
                access_token=id_token,
                expires_in=COGNITO_ID_TOKEN_TTL_SECONDS,
            ),
            refresh_token_value,
        )

    async def logout(
        self,
        user_id: UUID,
        refresh_token_value: str | None,
    ) -> None:
        """Log out a user by revoking their Cognito refresh token.

        Args:
            user_id: The authenticated user's ID.
            refresh_token_value: Optional refresh token to revoke.
        """
        if refresh_token_value:
            await self.cognito.revoke_token(refresh_token_value)

        logger.info("User logged out", extra={"user_id": str(user_id)})

        publish_event(
            catalog.USER_LOGOUT,
            payload={"user_id": str(user_id)},
        )

    async def change_password(
        self,
        user: User,
        current_password: str,
        new_password: str,
    ) -> None:
        """Change password for an authenticated user.

        Verifies the current password by re-authenticating with Cognito,
        then sets the new password via the admin API. This avoids needing
        a stored Cognito access token (design doc Section 3.1).

        Args:
            user: The authenticated user.
            current_password: Current password.
            new_password: New password.
        """
        await self.cognito.initiate_authentication(
            username=user.username,
            password=current_password,
        )
        await self.cognito.admin_set_user_password(
            username=user.username,
            password=new_password,
            permanent=True,
        )
        await self.cognito.admin_user_global_sign_out(username=user.username)

        logger.info("Password changed", extra={"user_id": str(user.id)})

        publish_event(
            catalog.PASSWORD_CHANGED,
            payload={
                "user_id": str(user.id),
                "email": user.email,
                "organization_id": str(user.organization_id) if user.organization_id else None,
            },
        )

    async def change_password_first_login(
        self,
        username: str,
        current_password: str,
        new_password: str,
    ) -> tuple[LoginResponse, str | None]:
        """Handle forced password change on first login.

        Args:
            username: Username.
            current_password: Temporary password.
            new_password: New permanent password.

        Returns:
            Tuple of (LoginResponse, refresh_token_value).
        """
        user = self._require_user(
            await self._find_user_by_username_or_email(username),
        )

        cognito_result = await self.cognito.initiate_authentication(
            username=username,
            password=current_password,
        )

        if cognito_result.get("ChallengeName") != "NEW_PASSWORD_REQUIRED":
            raise AuthenticationError("Password change not required")

        session_token = cognito_result.get("Session", "")
        challenge_result = await self.cognito.respond_to_authentication_challenge(
            session=session_token,
            challenge_name="NEW_PASSWORD_REQUIRED",
            responses={"USERNAME": username, "NEW_PASSWORD": new_password},
        )

        user.force_password_change = False
        return await self._complete_login(user, challenge_result)

    async def forgot_password(self, email: str) -> None:
        """Initiate forgot password flow.

        Args:
            email: User email address.
        """
        user = await self._find_user_by_email(email)
        if user is None:
            return

        if user.authentication_provider != "native":
            raise ValidationError(
                "SSO users cannot reset passwords",
                error_code=AUTH_SSO_NATIVE_ONLY,
            )

        await self.cognito.forgot_password(user.username)
        logger.info("Forgot password initiated", extra={"user_id": str(user.id)})

        publish_event(
            catalog.PASSWORD_RESET_REQUESTED,
            payload={
                "user_id": str(user.id),
                "email": user.email,
                "organization_id": str(user.organization_id) if user.organization_id else None,
            },
        )

    async def reset_password(
        self,
        email: str,
        code: str,
        new_password: str,
    ) -> None:
        """Reset password with verification code.

        Args:
            email: User email.
            code: Verification code from email.
            new_password: New password.
        """
        user = await self._find_user_by_email(email)
        if user is None:
            raise NotFoundError("User not found", resource_type="User")

        await self.cognito.confirm_forgot_password(
            username=user.username,
            code=code,
            new_password=new_password,
        )
        await self.cognito.admin_user_global_sign_out(username=user.username)

        logger.info("Password reset completed", extra={"user_id": str(user.id)})

    async def accept_invitation(
        self,
        token: str,
        password: str,
    ) -> tuple[LoginResponse, str | None]:
        """Accept an invitation and set initial password.

        Args:
            token: Invitation token from URL.
            password: New password.

        Returns:
            Tuple of (LoginResponse, refresh_token_value).
        """
        result = await self.session.execute(select(User).where(User.invitation_token == token))
        user = result.scalar_one_or_none()

        if user is None:
            raise ValidationError(
                "Invalid invitation token",
                error_code=AUTH_INVITATION_INVALID,
            )

        if user.invitation_expires_at and user.invitation_expires_at < datetime.now(UTC):
            raise ValidationError(
                "Invitation has expired",
                error_code=AUTH_INVITATION_EXPIRED,
            )

        await self.cognito.admin_set_user_password(
            username=user.username,
            password=password,
            permanent=True,
        )

        user.status = "active"
        user.is_active = True
        user.invitation_token = None
        user.invitation_expires_at = None
        user.force_password_change = False

        cognito_result = await self.cognito.initiate_authentication(
            username=user.username,
            password=password,  # gitleaks:ignore
        )

        return await self._complete_login(user, cognito_result)

    async def setup_mfa(
        self,
        user: User,
        mfa_type: str,
        current_password: str,
        phone_number: str | None = None,
    ) -> MfaSetupResponse:
        """Set up MFA for a user.

        Re-authenticates to obtain a Cognito access token for MFA setup,
        since the backend does not store Cognito tokens (design doc Section 3.1).

        Args:
            user: The authenticated user.
            mfa_type: MFA type (TOTP or SMS).
            current_password: User's current password for re-authentication.
            phone_number: Phone number for SMS MFA.

        Returns:
            MFA setup response with secret key or message.
        """
        if mfa_type == "TOTP":
            cognito_result = await self.cognito.initiate_authentication(
                username=user.username,
                password=current_password,
            )
            authentication_result = cognito_result.get("AuthenticationResult", {})
            cognito_access_token = authentication_result.get("AccessToken", "")
            result = await self.cognito.associate_software_token(
                access_token=cognito_access_token,
            )
            return MfaSetupResponse(
                secret_key=result.get("SecretCode"),
                message="Scan the QR code or enter the secret key in your authenticator app",
            )

        return MfaSetupResponse(message="SMS MFA setup initiated")

    async def verify_mfa(
        self,
        mfa_code: str,
        mfa_session: str,
    ) -> tuple[LoginResponse, str | None]:
        """Verify MFA code and complete authentication.

        Args:
            mfa_code: The MFA code from authenticator.
            mfa_session: Session from initial login challenge.

        Returns:
            Tuple of (LoginResponse, refresh_token_value).
        """
        try:
            cognito_result = await self.cognito.respond_to_authentication_challenge(
                session=mfa_session,
                challenge_name="SOFTWARE_TOKEN_MFA",
                responses={"SOFTWARE_TOKEN_MFA_CODE": mfa_code},
            )
        except ValidationError as error:
            raise ValidationError(
                "Invalid MFA code",
                error_code=AUTH_MFA_INVALID,
            ) from error

        username = cognito_result.get("ChallengeParameters", {}).get("USER_ID_FOR_SRP")
        if not username:
            raise AuthenticationError("MFA verification failed")

        user = await self._find_user_by_username_or_email(username)
        if user is None:
            raise NotFoundError(
                "User not found",
                resource_type="User",
                error_code="USER_NOT_FOUND",
            )
        return await self._complete_login(user, cognito_result)

    async def sso_authorize(self, provider: str) -> str:
        """Generate SSO authorization URL.

        Args:
            provider: SSO provider type (saml or oidc).

        Returns:
            Authorization redirect URL.
        """
        settings = get_settings()
        if not settings.cognito_domain:
            raise ValidationError(
                "SSO is not configured",
                error_code=AUTH_SSO_DISABLED,
            )

        base_url = f"https://{settings.cognito_domain}/oauth2/authorize"
        return (
            f"{base_url}"
            f"?response_type=code"
            f"&client_id={settings.cognito_app_client_id}"
            f"&identity_provider={provider}"
        )

    async def sso_callback(
        self,
        code: str | None,
        state: str | None,
        saml_response: str | None,
    ) -> tuple[LoginResponse, str | None]:
        """Handle SSO callback after provider authentication.

        Args:
            code: Authorization code from OIDC flow.
            state: State parameter for CSRF protection.
            saml_response: SAML assertion (for SAML flow).

        Returns:
            Tuple of (LoginResponse, refresh_token_value).
        """
        if not code and not saml_response:
            raise ValidationError(
                "Missing authorization code or SAML response",
                error_code=AUTH_SSO_CODE_INVALID,
            )

        raise ValidationError(
            "SSO callback not yet implemented",
            error_code=AUTH_SSO_DISABLED,
        )

    def _require_user(self, user: User | None) -> User:
        """Raise AuthenticationError if user is None.

        Used in login flows to avoid leaking user existence.

        Args:
            user: User or None from lookup.

        Returns:
            The User record.

        Raises:
            AuthenticationError: User not found.
        """
        if user is None:
            raise AuthenticationError(
                "Invalid credentials",
                error_code="INVALID_CREDENTIALS",
            )
        return user

    async def _find_user_by_username_or_email(self, username: str) -> User | None:
        """Look up user by username or email.

        Args:
            username: Username or email to search.

        Returns:
            The User record or None if not found.
        """
        result = await self.session.execute(
            select(User)
            .options(joinedload(User.organization), joinedload(User.role))
            .where((User.username == username) | (User.email == username))
        )
        return result.unique().scalar_one_or_none()

    async def _find_user_by_email(self, email: str) -> User | None:
        """Look up user by email only.

        Args:
            email: Email to search.

        Returns:
            The User record or None.
        """
        result = await self.session.execute(
            select(User).options(joinedload(User.organization)).where(User.email == email)
        )
        return result.unique().scalar_one_or_none()

    async def _load_user_by_id(self, user_id: UUID) -> User:
        """Load a user by ID with relationships.

        Args:
            user_id: User ID.

        Returns:
            The User record.

        Raises:
            NotFoundError: User not found.
        """
        result = await self.session.execute(
            select(User)
            .options(joinedload(User.organization), joinedload(User.role))
            .where(User.id == user_id)
        )
        user = result.unique().scalar_one_or_none()

        if user is None:
            raise NotFoundError(
                "User not found",
                resource_type="User",
                error_code="USER_NOT_FOUND",
            )

        return user

    def _validate_user_status(self, user: User) -> None:
        """Validate user status allows login.

        Args:
            user: User to validate.

        Raises:
            ValidationError: User is in invited status.
            AuthenticationError: User is deactivated.
        """
        if user.status == "invited":
            raise ValidationError(
                "User must accept invitation first",
                error_code=AUTH_USER_INVITED,
            )

        if user.status == "deactivated" or not user.is_active:
            raise AuthenticationError(
                "User account is deactivated",
                error_code=AUTH_USER_DEACTIVATED,
            )

    def _validate_organization_active(self, user: User) -> None:
        """Validate user's organization is active.

        Args:
            user: User whose org to check.

        Raises:
            AuthenticationError: Organization is suspended.
        """
        if user.organization and not user.organization.is_active:
            raise AuthenticationError(
                "Organization is suspended",
                error_code=AUTH_ORG_SUSPENDED,
            )

    def _handle_challenge(
        self,
        cognito_result: CognitoAuthResult,
    ) -> LoginResponse:
        """Handle a Cognito authentication challenge.

        Args:
            cognito_result: Cognito response with challenge.

        Returns:
            LoginResponse indicating the challenge.
        """
        challenge_name = cognito_result.get("ChallengeName", "")
        session_token = cognito_result.get("Session", "")

        if challenge_name == "NEW_PASSWORD_REQUIRED":
            return LoginResponse(
                force_password_change=True,
                mfa_session=session_token,
            )

        if challenge_name in ("SOFTWARE_TOKEN_MFA", "SMS_MFA"):
            return LoginResponse(
                mfa_required=True,
                mfa_session=session_token,
            )

        return LoginResponse(mfa_session=session_token)

    async def _complete_login(
        self,
        user: User,
        cognito_result: CognitoAuthResult,
    ) -> tuple[LoginResponse, str | None]:
        """Extract Cognito tokens and finalize login.

        Args:
            user: Authenticated user.
            cognito_result: Cognito authentication result containing tokens.

        Returns:
            Tuple of (LoginResponse, refresh_token_value).
        """
        id_token, refresh_token = _extract_tokens(cognito_result)

        user.last_login_at = datetime.now(UTC)

        logger.info("Login succeeded", extra={"user_id": str(user.id)})

        publish_event(
            catalog.LOGIN_SUCCESS,
            payload={
                "user_id": str(user.id),
                "organization_id": str(user.organization_id) if user.organization_id else None,
            },
        )

        return (
            LoginResponse(
                access_token=id_token,
                expires_in=COGNITO_ID_TOKEN_TTL_SECONDS,
            ),
            refresh_token,
        )
