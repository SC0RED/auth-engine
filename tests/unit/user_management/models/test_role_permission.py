"""Tests for RolePermission model."""

from __future__ import annotations

from unittest.mock import MagicMock, PropertyMock, patch

from src.user_management.models.role_permission import RolePermission


class TestScreenCodeProperty:
    """Tests for screen_code property."""

    def test_returns_screen_code_from_relationship(self) -> None:
        mock_screen = MagicMock()
        mock_screen.code = "tenant_users"

        with patch.object(
            RolePermission,
            "screen",
            new_callable=PropertyMock,
            return_value=mock_screen,
        ):
            permission = MagicMock(spec=RolePermission)
            permission.screen = mock_screen
            # Call the real property via the class descriptor
            result = RolePermission.screen_code.fget(permission)

        assert result == "tenant_users"
