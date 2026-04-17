"""FastAPI dependencies for extracting authenticated user from request context.

When running behind API Gateway with a Cognito Authorizer, the validated
JWT claims are available in the request scope via Mangum. The Cognito ``sub``
claim identifies the user, and all application-level details (organization,
role, facility access) are looked up from the database.

Usage:
    from src.auth.dependencies import get_current_user

    @app.get("/profile")
    async def get_profile(user: UserClaims = Depends(get_current_user)):
        return {"user_id": user.user_id}
"""

from uuid import UUID

import jwt as pyjwt
from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import noload

from src.auth.models import UserClaims
from src.config import get_settings
from src.core.database.session import get_session
from src.exceptions import AuthenticationError
from src.logging import get_logger
from src.user_management.models import User
from src.user_management.models.organization import Organization
from src.user_management.models.role import Role

logger = get_logger(__name__)

_TENANT_ADMIN_ROLE_NAME = "TENANT_ADMIN"


def get_cognito_sub(request: Request) -> str:
    """Extract the user sub claim from request context.

    In Cognito mode: reads from API Gateway authorizer claims.
    In local mode: decodes the JWT from the Authorization header.

    Args:
        request: FastAPI/Starlette request object.

    Returns:
        The user sub string.

    Raises:
        AuthenticationError: If sub claim is missing or token is invalid.
    """
    settings = get_settings()

    if settings.auth_provider == "local":
        return _extract_sub_from_local_jwt(request)

    scope = request.scope
    aws_event = scope.get("aws.event", {})
    request_context = aws_event.get("requestContext", {})
    authorizer = request_context.get("authorizer", {})
    claims = authorizer.get("claims", {})

    cognito_sub = claims.get("sub", "")
    if not cognito_sub:
        raise AuthenticationError("Missing authentication token")

    return cognito_sub


def _extract_sub_from_local_jwt(request: Request) -> str:
    """Decode a locally-issued JWT from the Authorization header."""
    auth_header = request.headers.get("authorization", "")
    if not auth_header.startswith("Bearer "):
        raise AuthenticationError("Missing authentication token")

    token = auth_header[7:]
    settings = get_settings()
    secret = settings.jwt_secret_key or "local-dev-secret"

    try:
        payload = pyjwt.decode(token, secret, algorithms=["HS256"])
    except pyjwt.ExpiredSignatureError:
        raise AuthenticationError("Token expired")
    except pyjwt.InvalidTokenError:
        raise AuthenticationError("Invalid token")

    sub = payload.get("sub", "")
    if not sub:
        raise AuthenticationError("Missing authentication token")

    return sub


async def fetch_user_claims(
    session: AsyncSession,
    cognito_sub: str,
) -> UserClaims:
    """Look up a user by cognito_sub and build UserClaims from DB.

    Uses ``noload("*")`` to suppress eager-loading of relationships
    (organization, role, refresh_tokens, audit_logs, etc.) since only
    scalar columns are needed for authentication claims.

    Args:
        session: Database session.
        cognito_sub: The Cognito subject identifier.

    Returns:
        UserClaims populated from the database.

    Raises:
        AuthenticationError: If user is not found.
    """
    result = await session.execute(
        select(User, Role.name)
        .outerjoin(Role, User.role_id == Role.id)
        .where(User.cognito_sub == cognito_sub)
        .options(noload("*")),
    )
    row = result.one_or_none()

    if row is None:
        _log_user_not_found(cognito_sub)
        raise AuthenticationError("User not found")

    user, role_name = row.tuple()
    claims = _build_claims(user, cognito_sub, role_name=role_name)
    _log_authenticated_user(claims)
    return claims


async def fetch_user_with_org_status(
    session: AsyncSession,
    cognito_sub: str,
) -> tuple[UserClaims, bool | None]:
    """Fetch user claims and organization active status in one query.

    Performs a LEFT JOIN between users and organizations so the middleware
    can resolve the user and validate the organization in a single DB
    roundtrip instead of two separate queries.

    Args:
        session: Database session.
        cognito_sub: The Cognito subject identifier.

    Returns:
        Tuple of (UserClaims, org_is_active). org_is_active is None
        for internal users without an organization.

    Raises:
        AuthenticationError: If user is not found.
    """
    result = await session.execute(
        select(User, Organization.is_active, Role.name)
        .outerjoin(Organization, User.organization_id == Organization.id)
        .outerjoin(Role, User.role_id == Role.id)
        .where(User.cognito_sub == cognito_sub)
        .options(noload("*")),
    )
    row = result.one_or_none()

    if row is None:
        _log_user_not_found(cognito_sub)
        raise AuthenticationError("User not found")

    user, org_is_active, role_name = row.tuple()
    claims = _build_claims(user, cognito_sub, role_name=role_name)
    _log_authenticated_user(claims)
    return claims, org_is_active


async def get_current_user(
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> UserClaims:
    """FastAPI dependency that returns the authenticated user's claims.

    Checks ``request.state.user_claims`` first (populated by middleware).
    Falls back to a database lookup by Cognito sub if not cached.

    Args:
        request: FastAPI request object.
        session: Database session (injected by FastAPI).

    Returns:
        User claims populated from the database.
    """
    cached = getattr(request.state, "user_claims", None)
    if cached is not None:
        return cached

    cognito_sub = get_cognito_sub(request)
    return await fetch_user_claims(session, cognito_sub)


def _build_claims(
    user: User,
    cognito_sub: str,
    *,
    role_name: str | None = None,
) -> UserClaims:
    """Build UserClaims from a User model instance."""
    return UserClaims(
        sub=cognito_sub,
        email=user.email,
        email_verified=True,
        cognito_username=user.username,
        user_id=user.id,
        organization_id=user.organization_id,
        role_id=user.role_id,
        is_internal=user.is_internal,
        facility_ids=_parse_facility_ids(user.facility_access),
        has_all_facility_access=(role_name == _TENANT_ADMIN_ROLE_NAME),
        authentication_provider=user.authentication_provider,
    )


def _log_user_not_found(cognito_sub: str) -> None:
    """Log a warning when no DB user matches the cognito sub."""
    logger.warning(
        "No database user for cognito_sub",
        extra={"cognito_sub": cognito_sub},
    )


def _log_authenticated_user(claims: UserClaims) -> None:
    """Log successful user authentication."""
    logger.info(
        "Authenticated user",
        extra={
            "user_sub": claims.sub,
            "user_id": str(claims.user_id),
            "organization_id": (str(claims.organization_id) if claims.organization_id else None),
            "is_internal": claims.is_internal,
        },
    )


def _parse_facility_ids(
    facility_access: list[str] | None,
) -> list[UUID]:
    """Parse facility ID strings from the User model into UUIDs."""
    if not facility_access:
        return []
    return [UUID(fid) for fid in facility_access if fid]
