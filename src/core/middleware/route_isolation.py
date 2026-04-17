"""Route isolation middleware for enforcing tenant vs internal access.

This middleware enforces that tenant-scoped routes (/api/v1/*) can only be
accessed by tenant users (is_internal=false), and internal-scoped routes
(/internal/v1/*) can only be accessed by internal admin users (is_internal=true).

This prevents accidental cross-boundary access where a tenant user tries to
hit an internal endpoint, or an internal user accidentally uses a tenant
endpoint without proper context.

Usage:
    app.add_middleware(RouteIsolationMiddleware)
"""

from typing import TYPE_CHECKING

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from src.core.error_codes import FORBIDDEN
from src.logging import get_logger

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

logger = get_logger(__name__)


class RouteIsolationMiddleware(BaseHTTPMiddleware):
    """Middleware that enforces route-level access control by user type.

    Routes are divided into three categories:
    1. Tenant routes (/api/v1/*) - require is_internal=false
    2. Internal routes (/internal/v1/*) - require is_internal=true
    3. Auth routes (/api/v1/auth/*) - exempt from isolation checks

    This middleware runs after TenantContextMiddleware, so
    request.state.user_claims is already populated.
    """

    async def dispatch(
        self,
        request: Request,
        call_next: "Callable[[Request], Awaitable[Response]]",
    ) -> Response:
        """Enforce route isolation based on user type.

        Args:
            request: The incoming HTTP request.
            call_next: The next middleware or endpoint handler.

        Returns:
            HTTP response, either 403 JSONResponse or downstream handler response.
        """
        path = request.url.path

        # Public and auth routes bypass isolation checks
        if path in ("/", "/health") or path.startswith("/api/v1/auth/"):
            return await call_next(request)

        # Read user claims cached by TenantContextMiddleware
        user = getattr(request.state, "user_claims", None)
        if user is None:
            return await call_next(request)

        # Tenant routes: require tenant users (is_internal=false)
        if path.startswith("/api/v1/") and user.is_internal:
            logger.warning(
                "Internal user attempted tenant route",
                extra={
                    "user_id": str(user.user_id),
                    "path": path,
                },
            )
            return JSONResponse(
                status_code=403,
                content={
                    "error": {
                        "code": FORBIDDEN,
                        "message": "Internal users cannot access tenant routes",
                    },
                    "meta": {},
                },
            )

        # Internal routes: require internal users (is_internal=true)
        if path.startswith("/internal/v1/") and not user.is_internal:
            logger.warning(
                "Tenant user attempted internal route",
                extra={
                    "user_id": str(user.user_id),
                    "organization_id": str(user.organization_id),
                    "path": path,
                },
            )
            return JSONResponse(
                status_code=403,
                content={
                    "error": {
                        "code": FORBIDDEN,
                        "message": "Tenant users cannot access internal routes",
                    },
                    "meta": {},
                },
            )

        return await call_next(request)
