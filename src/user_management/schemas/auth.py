"""Authentication request and response schemas.

Pydantic models for all auth endpoints per design doc Section 10.1.
"""

from pydantic import BaseModel, EmailStr, Field


class LoginRequest(BaseModel):
    """Login request with username and password."""

    username: str = Field(min_length=1, description="Username or email")
    password: str = Field(min_length=1, description="User password")


class LoginResponse(BaseModel):
    """Login response with access token and optional MFA challenge."""

    access_token: str = ""
    token_type: str = "Bearer"
    expires_in: int = 3600
    mfa_required: bool = False
    mfa_session: str | None = None
    force_password_change: bool = False


class RefreshResponse(BaseModel):
    """Token refresh response."""

    access_token: str
    token_type: str = "Bearer"
    expires_in: int = 3600


class PasswordChangeRequest(BaseModel):
    """Password change request for authenticated users."""

    current_password: str = Field(min_length=1)
    new_password: str = Field(min_length=8)


class ForgotPasswordRequest(BaseModel):
    """Forgot password request with email."""

    email: EmailStr = Field(description="User email address")


class ResetPasswordRequest(BaseModel):
    """Reset password with verification code."""

    email: EmailStr = Field(description="User email address")
    reset_code: str = Field(min_length=1)
    new_password: str = Field(min_length=8)


class InvitationAcceptRequest(BaseModel):
    """Accept invitation and set password."""

    password: str = Field(min_length=8)


class MfaSetupRequest(BaseModel):
    """MFA setup request."""

    mfa_type: str = Field(description="TOTP or SMS")
    current_password: str = Field(
        min_length=1,
        description="Current password for re-authentication",
    )
    phone_number: str | None = None


class MfaSetupResponse(BaseModel):
    """MFA setup response with provisioning details."""

    qr_code: str | None = None
    secret_key: str | None = None
    message: str


class MfaVerifyRequest(BaseModel):
    """MFA verification request."""

    mfa_code: str = Field(min_length=1)
    mfa_session: str = Field(min_length=1)


class SsoInitiateRequest(BaseModel):
    """SSO initiation request."""

    provider: str = Field(description="saml or oidc")


class SsoCallbackRequest(BaseModel):
    """SSO callback with authorization code or SAML response."""

    code: str | None = None
    state: str | None = None
    saml_response: str | None = None
