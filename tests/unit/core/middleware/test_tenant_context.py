"""Unit tests for tenant context middleware."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from fastapi import Request, Response

from src.auth.models import UserClaims
from src.core.middleware.tenant_context import TenantContextMiddleware


def _build_request(
    path: str,
    user: UserClaims | None = None,
) -> MagicMock:
    """Build a mock request with optional cached user claims."""
    request = MagicMock(spec=Request)
    request.url.path = path
    request.state = SimpleNamespace(user_claims=user)
    return request


class TestTenantContextMiddleware:
    """Tests for TenantContextMiddleware."""

    @pytest.mark.asyncio
    async def test_skips_auth_routes(self) -> None:
        """Test that auth routes bypass tenant context validation."""
        middleware = TenantContextMiddleware(app=None)
        request = MagicMock(spec=Request)
        request.url.path = "/auth/login"
        call_next = AsyncMock(return_value=Response())

        response = await middleware.dispatch(request, call_next)

        assert response.status_code == 200
        call_next.assert_called_once_with(request)

    @pytest.mark.asyncio
    async def test_internal_user_bypasses_validation(self) -> None:
        """Test that internal users bypass tenant validation."""
        user = UserClaims(
            sub="user-123",
            email="admin@app.com",
            is_internal=True,
        )
        middleware = TenantContextMiddleware(app=None)
        request = _build_request("/internal/v1/users", user=user)
        call_next = AsyncMock(return_value=Response())

        response = await middleware.dispatch(request, call_next)

        assert response.status_code == 200
        assert request.state.is_internal is True
        assert request.state.organization_id is None
        call_next.assert_called_once_with(request)

    @pytest.mark.asyncio
    async def test_tenant_user_missing_organization_returns_403(self) -> None:
        """Test that tenant users without organization_id are rejected."""
        user = UserClaims(
            sub="user-123",
            email="user@tenant.com",
            is_internal=False,
            organization_id=None,
        )
        middleware = TenantContextMiddleware(app=None)
        request = _build_request("/api/v1/users", user=user)
        call_next = AsyncMock(return_value=Response())

        response = await middleware.dispatch(request, call_next)

        assert response.status_code == 403
        body = response.body.decode()
        assert "Organization context required" in body
        call_next.assert_not_called()

    @pytest.mark.asyncio
    async def test_active_organization_populates_request_state(self) -> None:
        """Test that active organizations populate request state."""
        org_id = uuid4()
        user = UserClaims(
            sub="user-123",
            email="user@tenant.com",
            is_internal=False,
            organization_id=org_id,
            user_id=uuid4(),
        )
        middleware = TenantContextMiddleware(app=None)
        request = _build_request("/api/v1/users", user=user)
        call_next = AsyncMock(return_value=Response())

        response = await middleware.dispatch(request, call_next)

        assert response.status_code == 200
        assert request.state.is_internal is False
        assert request.state.organization_id == org_id
        call_next.assert_called_once_with(request)


class TestValidateOrganization:
    """Tests for organization validation via non-cached dispatch path."""

    @pytest.mark.asyncio
    async def test_active_organization_dispatches_request(self) -> None:
        """Test that active organizations pass through to call_next."""
        org_id = uuid4()
        user = UserClaims(
            sub="user-123",
            email="user@tenant.com",
            is_internal=False,
            organization_id=org_id,
            user_id=uuid4(),
        )
        middleware = TenantContextMiddleware(app=None)
        call_next = AsyncMock(return_value=Response())

        request = MagicMock(spec=Request)
        request.url.path = "/api/v1/users"
        request.state = SimpleNamespace(user_claims=None)

        mock_session = AsyncMock()

        async def mock_get_session():
            yield mock_session

        with (
            patch(
                "src.core.middleware.tenant_context.get_session",
                mock_get_session,
            ),
            patch(
                "src.core.middleware.tenant_context.get_cognito_sub",
                return_value="user-123",
            ),
            patch(
                "src.core.middleware.tenant_context.fetch_user_with_org_status",
                return_value=(user, True),
            ),
        ):
            response = await middleware.dispatch(request, call_next)

        assert response.status_code == 200
        call_next.assert_called_once_with(request)
        assert request.state.organization_id == org_id

    @pytest.mark.asyncio
    async def test_inactive_organization_returns_403(self) -> None:
        """Test that inactive organizations are rejected."""
        user = UserClaims(
            sub="user-123",
            email="user@tenant.com",
            is_internal=False,
            organization_id=uuid4(),
            user_id=uuid4(),
        )
        middleware = TenantContextMiddleware(app=None)
        call_next = AsyncMock(return_value=Response())

        request = MagicMock(spec=Request)
        request.url.path = "/api/v1/users"
        request.state = SimpleNamespace(user_claims=None)

        mock_session = AsyncMock()

        async def mock_get_session():
            yield mock_session

        with (
            patch(
                "src.core.middleware.tenant_context.get_session",
                mock_get_session,
            ),
            patch(
                "src.core.middleware.tenant_context.get_cognito_sub",
                return_value="user-123",
            ),
            patch(
                "src.core.middleware.tenant_context.fetch_user_with_org_status",
                return_value=(user, False),
            ),
        ):
            response = await middleware.dispatch(request, call_next)

        assert response.status_code == 403
        body = response.body.decode()
        assert "Organization is not active" in body
        call_next.assert_not_called()

    @pytest.mark.asyncio
    async def test_organization_not_found_returns_403(self) -> None:
        """Test that non-existent organizations are rejected."""
        user = UserClaims(
            sub="user-123",
            email="user@tenant.com",
            is_internal=False,
            organization_id=uuid4(),
            user_id=uuid4(),
        )
        middleware = TenantContextMiddleware(app=None)
        call_next = AsyncMock(return_value=Response())

        request = MagicMock(spec=Request)
        request.url.path = "/api/v1/users"
        request.state = SimpleNamespace(user_claims=None)

        mock_session = AsyncMock()

        async def mock_get_session():
            yield mock_session

        with (
            patch(
                "src.core.middleware.tenant_context.get_session",
                mock_get_session,
            ),
            patch(
                "src.core.middleware.tenant_context.get_cognito_sub",
                return_value="user-123",
            ),
            patch(
                "src.core.middleware.tenant_context.fetch_user_with_org_status",
                return_value=(user, None),
            ),
        ):
            response = await middleware.dispatch(request, call_next)

        assert response.status_code == 403
        body = response.body.decode()
        assert "Organization not found" in body
        call_next.assert_not_called()
