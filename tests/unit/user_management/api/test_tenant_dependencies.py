"""Tests for shared tenant API dependencies."""

from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest

from src.auth.models import UserClaims
from src.exceptions import AuthorizationError
from src.user_management.api.tenant.dependencies import (
    get_tenant_scoped_session,
    validate_tenant_user,
)


class TestGetTenantScopedSession:
    """Tests for get_tenant_scoped_session dependency."""

    @pytest.mark.asyncio
    async def test_sets_tenant_context_and_returns_session(self) -> None:
        mock_session = AsyncMock()
        org_id = uuid4()
        user = UserClaims(
            sub="cognito-sub-123",
            email="test@example.com",
            cognito_username="testuser",
            user_id=uuid4(),
            organization_id=org_id,
            role_id=uuid4(),
        )

        with patch("src.user_management.api.tenant.dependencies.set_tenant_context") as mock_set:
            result = await get_tenant_scoped_session(session=mock_session, user=user)

        assert result is mock_session
        mock_set.assert_called_once_with(mock_session, tenant_id=str(org_id))

    @pytest.mark.asyncio
    async def test_raises_when_no_organization_id(self) -> None:
        mock_session = AsyncMock()
        user = UserClaims(
            sub="cognito-sub-123",
            email="test@example.com",
            cognito_username="testuser",
            user_id=uuid4(),
            organization_id=None,
            role_id=uuid4(),
        )

        with pytest.raises(AuthorizationError, match="not associated with an organization"):
            await get_tenant_scoped_session(session=mock_session, user=user)


class TestValidateTenantUser:
    """Tests for validate_tenant_user helper."""

    def test_returns_organization_id_for_tenant_user(self) -> None:
        org_id = uuid4()
        user = UserClaims(
            sub="cognito-sub-123",
            email="test@example.com",
            cognito_username="testuser",
            user_id=uuid4(),
            organization_id=org_id,
            role_id=uuid4(),
        )

        result = validate_tenant_user(user)

        assert result == org_id

    def test_raises_for_internal_user(self) -> None:
        user = UserClaims(
            sub="cognito-sub-123",
            email="test@example.com",
            cognito_username="testuser",
            user_id=uuid4(),
            is_internal=True,
        )

        with pytest.raises(AuthorizationError, match="Tenant access required"):
            validate_tenant_user(user)

    def test_raises_when_no_organization_id(self) -> None:
        user = UserClaims(
            sub="cognito-sub-123",
            email="test@example.com",
            cognito_username="testuser",
            user_id=uuid4(),
            organization_id=None,
            role_id=uuid4(),
        )

        with pytest.raises(AuthorizationError, match="Tenant access required"):
            validate_tenant_user(user)
