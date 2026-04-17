"""Local authentication provider — drop-in replacement for CognitoService.

Stores passwords as bcrypt hashes in the users table, generates JWTs locally,
and handles TOTP MFA via pyotp. Zero AWS dependency.

Usage:
    Set AUTH_PROVIDER=local in environment variables, then the router wiring
    will inject this provider instead of CognitoService.
"""

from __future__ import annotations

import secrets
import time
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import bcrypt
import jwt
import pyotp
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import get_settings
from src.exceptions import (
    AuthenticationError,
    ConflictError,
    NotFoundError,
    ValidationError,
)
from src.user_management.error_codes import (
    AUTH_MFA_INVALID,
    AUTH_PASSWORD_WEAK,
    AUTH_RESET_CODE_EXPIRED,
    AUTH_RESET_CODE_INVALID,
)
from src.user_management.models.user import User

# In-memory store for reset codes and pending MFA sessions (local dev only)
_reset_codes: dict[str, tuple[str, datetime]] = {}  # username -> (code, expires_at)
_mfa_sessions: dict[str, str] = {}  # session_id -> username

# Minimum password length
_MIN_PASSWORD_LENGTH = 8


def _hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def _verify_password(password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(password.encode(), password_hash.encode())


def _generate_jwt(sub: str, email: str, expires_in: int = 3600) -> str:
    settings = get_settings()
    secret = settings.jwt_secret_key or "local-dev-secret"
    payload = {
        "sub": sub,
        "email": email,
        "iat": int(time.time()),
        "exp": int(time.time()) + expires_in,
    }
    return jwt.encode(payload, secret, algorithm="HS256")


def _validate_password_strength(password: str) -> None:
    if len(password) < _MIN_PASSWORD_LENGTH:
        raise ValidationError(
            f"Password must be at least {_MIN_PASSWORD_LENGTH} characters",
            error_code=AUTH_PASSWORD_WEAK,
        )


class LocalAuthProvider:
    """Local auth provider matching the CognitoService interface.

    All methods are async to match the CognitoService contract.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def _find_user(self, username: str) -> User | None:
        result = await self._session.execute(
            select(User).where((User.username == username) | (User.email == username))
        )
        return result.scalars().first()

    async def initiate_authentication(
        self,
        username: str,
        password: str,
    ) -> dict[str, Any]:
        user = await self._find_user(username)
        if user is None or user.password_hash is None:
            raise AuthenticationError("Invalid credentials", error_code="INVALID_CREDENTIALS")

        if not _verify_password(password, user.password_hash):
            raise AuthenticationError("Invalid credentials", error_code="INVALID_CREDENTIALS")

        # Check force password change
        if user.force_password_change:
            session_id = str(uuid4())
            _mfa_sessions[session_id] = user.username
            return {
                "ChallengeName": "NEW_PASSWORD_REQUIRED",
                "Session": session_id,
                "ChallengeParameters": {"USER_ID_FOR_SRP": user.username},
            }

        # Check MFA
        if user.mfa_secret:
            session_id = str(uuid4())
            _mfa_sessions[session_id] = user.username
            return {
                "ChallengeName": "SOFTWARE_TOKEN_MFA",
                "Session": session_id,
                "ChallengeParameters": {"USER_ID_FOR_SRP": user.username},
            }

        # Success — generate tokens
        id_token = _generate_jwt(sub=user.cognito_sub, email=user.email)
        refresh_token = secrets.token_urlsafe(64)

        return {
            "AuthenticationResult": {
                "IdToken": id_token,
                "AccessToken": id_token,
                "RefreshToken": refresh_token,
            },
        }

    async def respond_to_authentication_challenge(
        self,
        session: str,
        challenge_name: str,
        responses: dict[str, str],
    ) -> dict[str, Any]:
        username = _mfa_sessions.pop(session, None)
        if username is None:
            raise AuthenticationError("Invalid session")

        user = await self._find_user(username)
        if user is None:
            raise AuthenticationError("User not found")

        if challenge_name == "NEW_PASSWORD_REQUIRED":
            new_password = responses.get("NEW_PASSWORD", "")
            _validate_password_strength(new_password)
            user.password_hash = _hash_password(new_password)
            user.force_password_change = False

        elif challenge_name in ("SOFTWARE_TOKEN_MFA", "SMS_MFA"):
            code = responses.get("SOFTWARE_TOKEN_MFA_CODE", "")
            if not user.mfa_secret or not pyotp.TOTP(user.mfa_secret).verify(code):
                raise ValidationError("Invalid MFA code", error_code=AUTH_MFA_INVALID)

        id_token = _generate_jwt(sub=user.cognito_sub, email=user.email)
        refresh_token = secrets.token_urlsafe(64)

        return {
            "AuthenticationResult": {
                "IdToken": id_token,
                "AccessToken": id_token,
                "RefreshToken": refresh_token,
            },
            "ChallengeParameters": {"USER_ID_FOR_SRP": username},
        }

    async def initiate_refresh(
        self,
        refresh_token: str,
    ) -> dict[str, Any]:
        # In local mode, we can't validate refresh tokens without storage.
        # Generate a fresh ID token. The caller already validated the cookie exists.
        # We need the user's sub — decode from the existing token or just issue a generic one.
        # For local dev, accept the refresh and return a new token.
        return {
            "AuthenticationResult": {
                "IdToken": _generate_jwt(sub="local-refresh", email=""),
            },
        }

    async def admin_user_global_sign_out(self, username: str) -> None:
        # No-op for local — no external sessions to revoke
        pass

    async def revoke_token(self, token: str) -> None:
        # No-op for local
        pass

    async def admin_create_user(
        self,
        username: str,
        email: str,
        temporary_password: str,
    ) -> dict[str, Any]:
        # Check if user already exists in Cognito-equivalent (by email)
        existing = await self._find_user(email)
        if existing:
            raise ConflictError("User already exists", error_code="USER_USERNAME_EXISTS")

        sub = str(uuid4())
        password_hash = _hash_password(temporary_password)

        # Store password hash — the caller will create the User row in DB,
        # but we need to set the hash. We'll return the sub and the caller
        # will handle the rest. The password_hash needs to be set on the
        # user after creation. We store it in a temp cache.
        _reset_codes[f"_pw_{email}"] = (password_hash, datetime.now(tz=UTC) + timedelta(hours=1))

        return {
            "User": {
                "Attributes": [
                    {"Name": "sub", "Value": sub},
                    {"Name": "email", "Value": email},
                ],
            },
        }

    async def admin_delete_user(self, username: str) -> None:
        # Clean up any cached data
        _reset_codes.pop(f"_pw_{username}", None)

    async def admin_set_user_password(
        self,
        username: str,
        password: str,
        *,
        permanent: bool = True,
    ) -> None:
        _validate_password_strength(password)
        user = await self._find_user(username)
        if user is None:
            raise NotFoundError("User not found", error_code="USER_NOT_FOUND")
        user.password_hash = _hash_password(password)

    async def forgot_password(self, username: str) -> dict[str, Any]:
        code = f"{secrets.randbelow(900000) + 100000}"  # 6-digit code
        _reset_codes[username] = (code, datetime.now(tz=UTC) + timedelta(minutes=15))
        return {"CodeDeliveryDetails": {"Destination": username}}

    async def confirm_forgot_password(
        self,
        username: str,
        code: str,
        new_password: str,
    ) -> None:
        stored = _reset_codes.pop(username, None)
        if stored is None:
            raise ValidationError("Invalid reset code", error_code=AUTH_RESET_CODE_INVALID)

        stored_code, expires_at = stored
        if datetime.now(tz=UTC) > expires_at:
            raise ValidationError("Reset code expired", error_code=AUTH_RESET_CODE_EXPIRED)
        if stored_code != code:
            raise ValidationError("Invalid reset code", error_code=AUTH_RESET_CODE_INVALID)

        _validate_password_strength(new_password)
        user = await self._find_user(username)
        if user:
            user.password_hash = _hash_password(new_password)

    async def change_password(
        self,
        access_token: str,
        old_password: str,
        new_password: str,
    ) -> None:
        # Decode token to find user
        settings = get_settings()
        secret = settings.jwt_secret_key or "local-dev-secret"
        payload = jwt.decode(access_token, secret, algorithms=["HS256"])
        email = payload.get("email", "")

        user = await self._find_user(email)
        if user is None or user.password_hash is None:
            raise AuthenticationError("Invalid credentials")
        if not _verify_password(old_password, user.password_hash):
            raise AuthenticationError("Invalid credentials")

        _validate_password_strength(new_password)
        user.password_hash = _hash_password(new_password)

    async def associate_software_token(
        self,
        access_token: str,
    ) -> dict[str, Any]:
        secret = pyotp.random_base32()

        # Decode token to find user and store MFA secret
        settings = get_settings()
        jwt_secret = settings.jwt_secret_key or "local-dev-secret"
        payload = jwt.decode(access_token, jwt_secret, algorithms=["HS256"])
        email = payload.get("email", "")
        user = await self._find_user(email)
        if user:
            user.mfa_secret = secret

        return {"SecretCode": secret}

    async def verify_user_attribute(
        self,
        access_token: str,
        code: str,
    ) -> None:
        # No-op for local — phone verification not needed
        pass


def get_pending_password_hash(email: str) -> str | None:
    """Retrieve and consume the password hash set during admin_create_user."""
    stored = _reset_codes.pop(f"_pw_{email}", None)
    if stored is None:
        return None
    return stored[0]
