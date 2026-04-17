"""Unit tests for route isolation middleware."""

from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from fastapi import Request, Response

from src.auth.models import UserClaims
from src.core.middleware.route_isolation import RouteIsolationMiddleware


def _build_request(
    path: str,
    user: UserClaims | None = None,
) -> MagicMock:
    """Build a mock request with optional cached user claims."""
    request = MagicMock(spec=Request)
    request.url.path = path
    request.state = MagicMock()
    request.state.user_claims = user
    return request


class TestRouteIsolationMiddleware:
    """Tests for RouteIsolationMiddleware."""

    @pytest.mark.asyncio
    async def test_auth_routes_bypass_isolation(self) -> None:
        """Test that auth routes bypass isolation checks."""
        middleware = RouteIsolationMiddleware(app=None)
        request = _build_request("/api/v1/auth/login")
        call_next = AsyncMock(return_value=Response())

        response = await middleware.dispatch(request, call_next)

        assert response.status_code == 200
        call_next.assert_called_once_with(request)

    @pytest.mark.asyncio
    async def test_tenant_user_can_access_tenant_routes(self) -> None:
        """Test that tenant users can access /api/v1/* routes."""
        user = UserClaims(
            sub="user-123",
            email="user@tenant.com",
            is_internal=False,
            organization_id=uuid4(),
        )
        middleware = RouteIsolationMiddleware(app=None)
        request = _build_request("/api/v1/users", user=user)
        call_next = AsyncMock(return_value=Response())

        response = await middleware.dispatch(request, call_next)

        assert response.status_code == 200
        call_next.assert_called_once_with(request)

    @pytest.mark.asyncio
    async def test_internal_user_blocked_from_tenant_routes(self) -> None:
        """Test that internal users cannot access /api/v1/* routes."""
        user = UserClaims(
            sub="user-123",
            email="admin@app.com",
            is_internal=True,
        )
        middleware = RouteIsolationMiddleware(app=None)
        request = _build_request("/api/v1/users", user=user)
        call_next = AsyncMock(return_value=Response())

        response = await middleware.dispatch(request, call_next)

        assert response.status_code == 403
        body = response.body.decode()
        assert "Internal users cannot access tenant routes" in body
        call_next.assert_not_called()

    @pytest.mark.asyncio
    async def test_internal_user_can_access_internal_routes(self) -> None:
        """Test that internal users can access /internal/v1/* routes."""
        user = UserClaims(
            sub="user-123",
            email="admin@app.com",
            is_internal=True,
        )
        middleware = RouteIsolationMiddleware(app=None)
        request = _build_request("/internal/v1/users", user=user)
        call_next = AsyncMock(return_value=Response())

        response = await middleware.dispatch(request, call_next)

        assert response.status_code == 200
        call_next.assert_called_once_with(request)

    @pytest.mark.asyncio
    async def test_tenant_user_blocked_from_internal_routes(self) -> None:
        """Test that tenant users cannot access /internal/v1/* routes."""
        user = UserClaims(
            sub="user-123",
            email="user@tenant.com",
            is_internal=False,
            organization_id=uuid4(),
        )
        middleware = RouteIsolationMiddleware(app=None)
        request = _build_request("/internal/v1/users", user=user)
        call_next = AsyncMock(return_value=Response())

        response = await middleware.dispatch(request, call_next)

        assert response.status_code == 403
        body = response.body.decode()
        assert "Tenant users cannot access internal routes" in body
        call_next.assert_not_called()

    @pytest.mark.asyncio
    async def test_non_versioned_routes_pass_through(self) -> None:
        """Test that routes outside /api/v1 and /internal/v1 pass through."""
        middleware = RouteIsolationMiddleware(app=None)
        request = _build_request("/health")
        call_next = AsyncMock(return_value=Response())

        response = await middleware.dispatch(request, call_next)

        assert response.status_code == 200
        call_next.assert_called_once_with(request)
