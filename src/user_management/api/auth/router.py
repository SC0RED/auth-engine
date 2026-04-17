"""Authentication API endpoints.

12 endpoints per design doc Section 10.1.
Router prefix is /auth (main.py adds /api/v1).
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Cookie, Depends, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.dependencies import get_current_user
from src.auth.models import UserClaims
from src.config import get_settings
from src.core.database.session import get_session
from src.core.schemas.envelope import create_response
from src.exceptions import AuthenticationError
from src.logging import get_logger
from src.user_management.models.user import User
from src.user_management.schemas.auth import (
    ForgotPasswordRequest,
    InvitationAcceptRequest,
    LoginRequest,
    MfaSetupRequest,
    MfaVerifyRequest,
    PasswordChangeRequest,
    ResetPasswordRequest,
    SsoCallbackRequest,
)
from src.user_management.services.auth_service import AuthService
from src.user_management.services.cognito_service import CognitoService
from src.user_management.services.local_auth_provider import LocalAuthProvider

logger = get_logger(__name__)

router = APIRouter(prefix="/auth", tags=["auth"])

REFRESH_COOKIE_NAME = "refresh_token"
REFRESH_COOKIE_MAX_AGE = 7 * 24 * 60 * 60


def _build_authentication_service(session: AsyncSession) -> AuthService:
    """Build AuthService with configured auth provider.

    Uses LocalAuthProvider when AUTH_PROVIDER=local, CognitoService otherwise.
    """
    settings = get_settings()
    if settings.auth_provider == "local":
        provider = LocalAuthProvider(session=session)
    else:
        provider = CognitoService(
            user_pool_id=settings.cognito_user_pool_id,
            client_id=settings.cognito_app_client_id,
        )
    return AuthService(cognito=provider, session=session)


def _set_refresh_cookie(response: Response, token: str) -> None:
    """Set the refresh token as an HTTP-only cookie.

    Args:
        response: FastAPI response object.
        token: Raw refresh token value.
    """
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=token,
        max_age=REFRESH_COOKIE_MAX_AGE,
        httponly=True,
        secure=True,
        samesite="strict",
    )


def _clear_refresh_cookie(response: Response) -> None:
    """Clear the refresh token cookie.

    Args:
        response: FastAPI response object.
    """
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        httponly=True,
        secure=True,
        samesite="strict",
    )


async def _load_database_user(
    user_id: UUID,
    session: AsyncSession,
) -> User:
    """Load a User record from the database by ID.

    Args:
        user_id: The user UUID.
        session: Database session.

    Returns:
        The User database record.

    Raises:
        AuthenticationError: If user not found.
    """
    result = await session.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise AuthenticationError("User not found")
    return user


@router.post("/login")
async def handle_login(
    body: LoginRequest,
    response: Response,
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    """Authenticate user with username and password.

    Args:
        body: Login credentials.
        response: FastAPI response for cookie setting.
        session: Database session.

    Returns:
        Success envelope with login response.
    """
    service = _build_authentication_service(session)
    login_response, refresh_token = await service.login(body.username, body.password)

    if refresh_token:
        _set_refresh_cookie(response, refresh_token)

    return create_response(login_response.model_dump())


@router.post("/refresh")
async def handle_refresh(
    response: Response,
    session: AsyncSession = Depends(get_session),
    refresh_token: str | None = Cookie(default=None),
) -> dict[str, object]:
    """Refresh access token using refresh token cookie.

    Args:
        response: FastAPI response for cookie setting.
        session: Database session.
        refresh_token: Refresh token from cookie.

    Returns:
        Success envelope with new access token.
    """
    if not refresh_token:
        raise AuthenticationError("No refresh token provided")

    service = _build_authentication_service(session)
    refresh_response, new_refresh = await service.refresh(refresh_token)

    _set_refresh_cookie(response, new_refresh)

    return create_response(refresh_response.model_dump())


@router.post("/logout")
async def handle_logout(
    response: Response,
    session: AsyncSession = Depends(get_session),
    user: UserClaims = Depends(get_current_user),
    refresh_token: str | None = Cookie(default=None),
) -> dict[str, object]:
    """Log out the authenticated user.

    Args:
        response: FastAPI response for cookie clearing.
        session: Database session.
        user: Authenticated user claims.
        refresh_token: Refresh token from cookie.

    Returns:
        Success envelope with logout confirmation.
    """
    service = _build_authentication_service(session)
    if user.user_id is None:
        raise AuthenticationError("User ID is required")
    await service.logout(user.user_id, refresh_token)

    _clear_refresh_cookie(response)

    return create_response({"message": "Logged out successfully"})


@router.post("/password/change")
async def handle_change_password(
    body: PasswordChangeRequest,
    session: AsyncSession = Depends(get_session),
    user: UserClaims = Depends(get_current_user),
) -> dict[str, object]:
    """Change password for authenticated user.

    Args:
        body: Password change request.
        session: Database session.
        user: Authenticated user claims.

    Returns:
        Success envelope confirming password change.
    """
    if not user.user_id:
        raise AuthenticationError("User ID not found in token")

    service = _build_authentication_service(session)
    database_user = await _load_database_user(user.user_id, session)

    await service.change_password(
        user=database_user,
        current_password=body.current_password,
        new_password=body.new_password,
    )

    return create_response({"message": "Password changed successfully"})


@router.post("/password/change-first-login")
async def handle_change_password_first_login(
    body: PasswordChangeRequest,
    response: Response,
    session: AsyncSession = Depends(get_session),
    user: UserClaims = Depends(get_current_user),
) -> dict[str, object]:
    """Change password on first login (forced change).

    Args:
        body: Password change request.
        response: FastAPI response for cookie setting.
        session: Database session.
        user: Authenticated user claims.

    Returns:
        Success envelope with login response.
    """
    service = _build_authentication_service(session)
    login_response, refresh_token = await service.change_password_first_login(
        username=user.cognito_username,
        current_password=body.current_password,
        new_password=body.new_password,
    )

    if refresh_token:
        _set_refresh_cookie(response, refresh_token)

    return create_response(login_response.model_dump())


@router.post("/password/reset-request")
async def handle_forgot_password(
    body: ForgotPasswordRequest,
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    """Initiate forgot password flow.

    Args:
        body: Forgot password request with email.
        session: Database session.

    Returns:
        Success envelope with confirmation message.
    """
    service = _build_authentication_service(session)
    await service.forgot_password(body.email)

    return create_response({"message": "If an account exists, a reset code has been sent"})


@router.post("/password/reset")
async def handle_reset_password(
    body: ResetPasswordRequest,
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    """Reset password with verification code.

    Args:
        body: Reset password request.
        session: Database session.

    Returns:
        Success envelope confirming password reset.
    """
    service = _build_authentication_service(session)
    await service.reset_password(
        email=body.email,
        code=body.reset_code,
        new_password=body.new_password,
    )

    return create_response({"message": "Password reset successfully"})


@router.post("/invitation/accept/{token}")
async def handle_accept_invitation(
    token: str,
    body: InvitationAcceptRequest,
    response: Response,
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    """Accept invitation and set initial password.

    Args:
        token: Invitation token from URL path.
        body: Invitation accept request with password.
        response: FastAPI response for cookie setting.
        session: Database session.

    Returns:
        Success envelope with login response.
    """
    service = _build_authentication_service(session)
    login_response, refresh_token = await service.accept_invitation(token, body.password)

    if refresh_token:
        _set_refresh_cookie(response, refresh_token)

    return create_response(login_response.model_dump())


@router.post("/mfa/setup")
async def handle_setup_mfa(
    body: MfaSetupRequest,
    session: AsyncSession = Depends(get_session),
    user: UserClaims = Depends(get_current_user),
) -> dict[str, object]:
    """Set up MFA for authenticated user.

    Args:
        body: MFA setup request.
        session: Database session.
        user: Authenticated user claims.

    Returns:
        Success envelope with MFA setup details.
    """
    if not user.user_id:
        raise AuthenticationError("User ID not found in token")

    service = _build_authentication_service(session)
    database_user = await _load_database_user(user.user_id, session)

    mfa_response = await service.setup_mfa(
        user=database_user,
        mfa_type=body.mfa_type,
        current_password=body.current_password,
        phone_number=body.phone_number,
    )

    return create_response(mfa_response.model_dump())


@router.post("/mfa/verify")
async def handle_verify_mfa(
    body: MfaVerifyRequest,
    response: Response,
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    """Verify MFA code and complete authentication.

    Args:
        body: MFA verification request.
        response: FastAPI response for cookie setting.
        session: Database session.

    Returns:
        Success envelope with login response.
    """
    service = _build_authentication_service(session)
    login_response, refresh_token = await service.verify_mfa(body.mfa_code, body.mfa_session)

    if refresh_token:
        _set_refresh_cookie(response, refresh_token)

    return create_response(login_response.model_dump())


@router.get("/sso/authorize")
async def handle_sso_authorize(
    provider: str,
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    """Generate SSO authorization redirect URL.

    Args:
        provider: SSO provider type (saml or oidc).
        session: Database session.

    Returns:
        Success envelope with redirect URL.
    """
    service = _build_authentication_service(session)
    redirect_url = await service.sso_authorize(provider)

    return create_response({"redirect_url": redirect_url})


@router.post("/sso/callback")
async def handle_sso_callback(
    body: SsoCallbackRequest,
    response: Response,
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    """Handle SSO callback from identity provider.

    Args:
        body: SSO callback data.
        response: FastAPI response for cookie setting.
        session: Database session.

    Returns:
        Success envelope with login response.
    """
    service = _build_authentication_service(session)
    login_response, refresh_token = await service.sso_callback(
        code=body.code,
        state=body.state,
        saml_response=body.saml_response,
    )

    if refresh_token:
        _set_refresh_cookie(response, refresh_token)

    return create_response(login_response.model_dump())
