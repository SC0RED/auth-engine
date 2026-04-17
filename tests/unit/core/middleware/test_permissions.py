"""Unit tests for permission enforcement."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest

from src.auth.models import UserClaims
from src.core.middleware.permissions import (
    _permission_cache,
    check_requires_permission,
    clear_permission_cache,
    get_role_permissions,
    invalidate_role_cache,
    load_user_permissions,
)
from src.exceptions import AuthorizationError


@pytest.fixture(autouse=True)
def _clear_cache():
    """Clear the permission cache before each test."""
    clear_permission_cache()
    yield
    clear_permission_cache()


class TestGetRolePermissions:
    """Tests for get_role_permissions database query."""

    @pytest.mark.asyncio
    async def test_loads_permissions_from_database(self) -> None:
        """Test that permissions are loaded via DB query."""
        role_id = uuid4()
        mock_session = AsyncMock()
        mock_session.execute = AsyncMock(
            return_value=AsyncMock(
                all=lambda: [
                    ("tenant_users", True, True, True, False),
                    ("tenant_roles", True, False, False, False),
                ],
            ),
        )

        permissions = await get_role_permissions(mock_session, role_id)

        assert ("tenant_users", "view") in permissions
        assert ("tenant_users", "create") in permissions
        assert ("tenant_users", "edit") in permissions
        assert ("tenant_users", "delete") not in permissions
        assert ("tenant_roles", "view") in permissions
        assert ("tenant_roles", "create") not in permissions

    @pytest.mark.asyncio
    async def test_caches_results_on_second_call(self) -> None:
        """Test that results are cached and DB is not queried again."""
        role_id = uuid4()
        mock_session = AsyncMock()
        mock_session.execute = AsyncMock(
            return_value=AsyncMock(
                all=lambda: [("tenant_users", True, False, False, False)],
            ),
        )

        # First call queries DB
        result1 = await get_role_permissions(mock_session, role_id)
        # Second call should use cache
        result2 = await get_role_permissions(mock_session, role_id)

        assert result1 == result2
        assert mock_session.execute.call_count == 1

    @pytest.mark.asyncio
    async def test_different_roles_queried_independently(self) -> None:
        """Test that different role IDs have separate cache entries."""
        role_id_1 = uuid4()
        role_id_2 = uuid4()
        mock_session = AsyncMock()
        mock_session.execute = AsyncMock(
            return_value=AsyncMock(
                all=lambda: [("tenant_users", True, False, False, False)],
            ),
        )

        await get_role_permissions(mock_session, role_id_1)
        await get_role_permissions(mock_session, role_id_2)

        assert mock_session.execute.call_count == 2

    @pytest.mark.asyncio
    async def test_returns_empty_set_for_role_without_permissions(self) -> None:
        """Test that a role with no permissions returns empty set."""
        role_id = uuid4()
        mock_session = AsyncMock()
        mock_session.execute = AsyncMock(
            return_value=AsyncMock(all=list),
        )

        permissions = await get_role_permissions(mock_session, role_id)

        assert permissions == set()


class TestLoadUserPermissions:
    """Tests for load_user_permissions function."""

    @pytest.mark.asyncio
    async def test_internal_user_gets_wildcard_permissions(self) -> None:
        """Test that internal users get all permissions."""
        user = UserClaims(
            sub="user-123",
            email="admin@app.com",
            is_internal=True,
        )
        mock_session = AsyncMock()

        permissions = await load_user_permissions(user, mock_session)

        assert ("*", "*") in permissions

    @pytest.mark.asyncio
    async def test_user_without_role_gets_empty_permissions(self) -> None:
        """Test that users without role_id get no permissions."""
        user = UserClaims(
            sub="user-123",
            email="user@tenant.com",
            is_internal=False,
            role_id=None,
        )
        mock_session = AsyncMock()

        permissions = await load_user_permissions(user, mock_session)

        assert permissions == set()

    @pytest.mark.asyncio
    async def test_tenant_user_loads_role_permissions(self) -> None:
        """Test that tenant users load permissions from database."""
        role_id = uuid4()
        user = UserClaims(
            sub="user-123",
            email="user@tenant.com",
            is_internal=False,
            role_id=role_id,
        )
        mock_session = AsyncMock()
        mock_session.execute = AsyncMock(
            return_value=AsyncMock(
                all=lambda: [
                    ("tenant_users", True, False, True, False),
                ],
            ),
        )

        permissions = await load_user_permissions(user, mock_session)

        assert ("tenant_users", "view") in permissions
        assert ("tenant_users", "edit") in permissions
        assert ("tenant_users", "create") not in permissions


class TestCheckRequiresPermission:
    """Tests for check_requires_permission dependency factory."""

    @pytest.mark.asyncio
    @patch("src.core.middleware.permissions.load_user_permissions")
    async def test_allows_access_with_required_permission(
        self,
        mock_load_permissions: AsyncMock,
    ) -> None:
        """Test that access is granted when user has required permission."""
        user = UserClaims(
            sub="user-123",
            email="user@tenant.com",
            is_internal=False,
            role_id=uuid4(),
        )
        mock_session = AsyncMock()
        mock_load_permissions.return_value = {
            ("tenant_users", "view"),
            ("tenant_users", "edit"),
        }

        check_permission = check_requires_permission("tenant_users", "view")

        # Should not raise
        await check_permission(user=user, session=mock_session)

    @pytest.mark.asyncio
    @patch("src.core.middleware.permissions.load_user_permissions")
    async def test_allows_access_with_wildcard_permission(
        self,
        mock_load_permissions: AsyncMock,
    ) -> None:
        """Test that access is granted when user has wildcard permission."""
        user = UserClaims(
            sub="user-123",
            email="admin@app.com",
            is_internal=True,
        )
        mock_session = AsyncMock()
        mock_load_permissions.return_value = {("*", "*")}

        check_permission = check_requires_permission(
            "tenant_users",
            "delete",
        )

        # Should not raise
        await check_permission(user=user, session=mock_session)

    @pytest.mark.asyncio
    @patch("src.core.middleware.permissions.load_user_permissions")
    async def test_denies_access_without_required_permission(
        self,
        mock_load_permissions: AsyncMock,
    ) -> None:
        """Test that access is denied when user lacks required permission."""
        user = UserClaims(
            sub="user-123",
            email="user@tenant.com",
            is_internal=False,
            role_id=uuid4(),
        )
        mock_session = AsyncMock()
        mock_load_permissions.return_value = {("tenant_users", "view")}

        check_permission = check_requires_permission(
            "tenant_users",
            "delete",
        )

        with pytest.raises(
            AuthorizationError,
            match="Insufficient permissions: tenant_users:delete",
        ):
            await check_permission(user=user, session=mock_session)

    @pytest.mark.asyncio
    @patch("src.core.middleware.permissions.load_user_permissions")
    async def test_denies_access_with_empty_permissions(
        self,
        mock_load_permissions: AsyncMock,
    ) -> None:
        """Test that access is denied when user has no permissions."""
        user = UserClaims(
            sub="user-123",
            email="user@tenant.com",
            is_internal=False,
            role_id=None,
        )
        mock_session = AsyncMock()
        mock_load_permissions.return_value = set()

        check_permission = check_requires_permission(
            "tenant_users",
            "view",
        )

        with pytest.raises(
            AuthorizationError,
            match="Insufficient permissions: tenant_users:view",
        ):
            await check_permission(user=user, session=mock_session)

    @pytest.mark.asyncio
    @patch("src.core.middleware.permissions.load_user_permissions")
    async def test_different_screen_codes_checked_independently(
        self,
        mock_load_permissions: AsyncMock,
    ) -> None:
        """Test that different screen codes are checked independently."""
        user = UserClaims(
            sub="user-123",
            email="user@tenant.com",
            is_internal=False,
            role_id=uuid4(),
        )
        mock_session = AsyncMock()
        mock_load_permissions.return_value = {("tenant_users", "view")}

        # tenant_users:view should pass
        check_users = check_requires_permission("tenant_users", "view")
        await check_users(user=user, session=mock_session)

        # tenant_roles:view should fail
        check_roles = check_requires_permission("tenant_roles", "view")
        with pytest.raises(AuthorizationError):
            await check_roles(user=user, session=mock_session)


class TestCacheManagement:
    """Tests for cache invalidation functions."""

    @pytest.mark.asyncio
    async def test_clear_permission_cache_empties_cache(self) -> None:
        """Test that clear_permission_cache removes all entries."""
        role_id = uuid4()
        mock_session = AsyncMock()
        mock_session.execute = AsyncMock(
            return_value=AsyncMock(all=list),
        )

        await get_role_permissions(mock_session, role_id)
        assert len(_permission_cache) == 1

        clear_permission_cache()

        assert len(_permission_cache) == 0

    @pytest.mark.asyncio
    async def test_invalidate_role_cache_removes_single_entry(self) -> None:
        """Test that invalidate_role_cache removes only the target role."""
        role_id_1 = uuid4()
        role_id_2 = uuid4()
        mock_session = AsyncMock()
        mock_session.execute = AsyncMock(
            return_value=AsyncMock(all=list),
        )

        await get_role_permissions(mock_session, role_id_1)
        await get_role_permissions(mock_session, role_id_2)
        assert len(_permission_cache) == 2

        invalidate_role_cache(role_id_1)

        assert len(_permission_cache) == 1
        assert str(role_id_1) not in _permission_cache
        assert str(role_id_2) in _permission_cache
