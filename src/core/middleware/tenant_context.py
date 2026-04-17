"""Tenant context middleware for multi-tenant isolation.

This middleware extracts the Cognito sub from the validated JWT, looks up
the user in the database, and verifies the organization is active. The
resolved UserClaims are cached in request.state for downstream use.

The middleware enforces that tenant users can only access data from active
organizations. Suspended or churned organizations are blocked at the middleware
level before any business logic executes.

Usage:
    app.add_middleware(TenantContextMiddleware)
"""

from collections.abc import Awaitable, Callable

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.middleware.base import BaseHTTPMiddleware

from src.auth.dependencies import (
    fetch_user_with_org_status,
    get_cognito_sub,
)
from src.auth.models import UserClaims
from src.core.database.session import get_session
from src.core.error_codes import FORBIDDEN
from src.logging import get_logger

logger = get_logger(__name__)


class TenantContextMiddleware(BaseHTTPMiddleware):
    """Middleware that validates and injects tenant context into request state.

    For each authenticated request, this middleware:
    1. Fetches user + organization status in a single DB query
    2. Returns 403 if organization is inactive/suspended/churned
    3. Populates request.state with user_claims, organization_id, is_internal

    Auth routes (/auth/*) bypass tenant context validation since users
    may not have a valid organization context during authentication flows.
    """

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        """Process request and inject tenant context.

        Args:
            request: The incoming HTTP request.
            call_next: The next middleware or endpoint handler.

        Returns:
            HTTP response, either 403 JSONResponse or downstream handler response.
        """
        if is_public_route(request):
            return await call_next(request)

        # Use cached claims if already resolved (test middleware).
        # Pass org_is_active=True to trust the cache while still
        # enforcing structural checks (e.g. org_id required).
        cached = getattr(request.state, "user_claims", None)
        if cached is not None:
            error_response = _validate_organization(cached, org_is_active=True)
            if error_response is not None:
                return error_response
            _set_request_context(request, cached)
            return await call_next(request)

        # Single DB query: resolve user + check org active status
        session_generator = get_session()
        session: AsyncSession = await anext(session_generator)

        try:
            cognito_sub = get_cognito_sub(request)
            user, org_is_active = await fetch_user_with_org_status(
                session,
                cognito_sub,
            )
            request.state.user_claims = user
            error_response = _validate_organization(user, org_is_active=org_is_active)
            if error_response is not None:
                return error_response
            _set_request_context(request, user)
        finally:
            await session.close()

        return await call_next(request)


def _validate_organization(
    user: UserClaims,
    *,
    org_is_active: bool | None,
) -> JSONResponse | None:
    """Validate tenant organization context.

    Internal users bypass validation. Tenant users must have an active
    organization.

    Returns a 403 JSONResponse if validation fails, or None if valid.
    Middleware cannot raise exceptions that FastAPI's exception handler
    catches, so we return responses directly.

    Args:
        user: Resolved user claims.
        org_is_active: Organization active flag from the DB join.

    Returns:
        JSONResponse with 403 if validation fails, None otherwise.
    """
    if user.is_internal:
        return None

    if not user.organization_id:
        logger.warning(
            "Tenant user missing organization_id",
            extra={"user_id": str(user.user_id)},
        )
        return JSONResponse(
            status_code=403,
            content={
                "error": {
                    "code": FORBIDDEN,
                    "message": "Organization context required",
                },
                "meta": {},
            },
        )

    if org_is_active is None:
        logger.warning(
            "Organization not found",
            extra={"organization_id": str(user.organization_id)},
        )
        return JSONResponse(
            status_code=403,
            content={
                "error": {
                    "code": FORBIDDEN,
                    "message": "Organization not found",
                },
                "meta": {},
            },
        )

    if not org_is_active:
        logger.warning(
            "Organization inactive",
            extra={
                "organization_id": str(user.organization_id),
                "user_id": str(user.user_id),
            },
        )
        return JSONResponse(
            status_code=403,
            content={
                "error": {
                    "code": FORBIDDEN,
                    "message": "Organization is not active",
                },
                "meta": {},
            },
        )

    return None


def _set_request_context(
    request: Request,
    user: UserClaims,
) -> None:
    """Populate request.state fields from resolved user claims."""
    request.state.user_claims = user
    request.state.is_internal = user.is_internal
    request.state.organization_id = None if user.is_internal else user.organization_id

    if user.is_internal:
        logger.info(
            "Internal user access",
            extra={"user_id": str(user.user_id)},
        )
    else:
        logger.info(
            "Tenant context established",
            extra={
                "organization_id": str(user.organization_id),
                "user_id": str(user.user_id),
            },
        )


def is_public_route(request: Request) -> bool:
    """Check if the request is for a public or auth route."""
    path = request.url.path
    return path in ("/", "/health") or path.startswith("/auth/")
