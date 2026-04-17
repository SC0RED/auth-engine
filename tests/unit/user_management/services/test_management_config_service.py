"""Tests for management config service."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from src.exceptions import NotFoundError
from src.user_management.services.management_config_service import (
    ManagementConfigService,
)


def _make_org_with_config(
    *,
    can_manage_child_roles: bool = True,
    can_manage_child_users: bool = False,
    can_view_child_dashboard: bool = True,
    can_receive_child_alerts: bool = False,
) -> MagicMock:
    """Build a mock Organization with management config flags."""
    mock_org = MagicMock()
    mock_org.id = uuid4()
    mock_org.name = "Test Org"
    mock_org.path = f"test_org_{mock_org.id.hex[:8]}"
    mock_org.can_manage_child_roles = can_manage_child_roles
    mock_org.can_manage_child_users = can_manage_child_users
    mock_org.can_view_child_dashboard = can_view_child_dashboard
    mock_org.can_receive_child_alerts = can_receive_child_alerts
    return mock_org


def _make_session(org=None) -> AsyncMock:
    """Build a mock async session."""
    session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = org
    session.execute = AsyncMock(return_value=mock_result)
    session.flush = AsyncMock()
    return session


class TestGetManagementConfig:
    """Tests for get_management_config method."""

    @pytest.mark.asyncio
    async def test_get_management_config_returns_current_flags(self) -> None:
        org = _make_org_with_config(
            can_manage_child_roles=True,
            can_manage_child_users=False,
            can_view_child_dashboard=True,
            can_receive_child_alerts=False,
        )
        session = _make_session(org)
        service = ManagementConfigService(session=session)

        result = await service.get_management_config(org.id)

        assert result.organization_id == org.id
        assert result.can_manage_child_roles is True
        assert result.can_manage_child_users is False
        assert result.can_view_child_dashboard is True
        assert result.can_receive_child_alerts is False

    @pytest.mark.asyncio
    async def test_get_management_config_not_found_raises_not_found_error(
        self,
    ) -> None:
        session = _make_session(None)
        service = ManagementConfigService(session=session)

        with pytest.raises(NotFoundError, match="Organization"):
            await service.get_management_config(uuid4())


class TestUpdateManagementConfig:
    """Tests for update_management_config method."""

    @pytest.mark.asyncio
    async def test_update_management_config_propagates_to_children(
        self,
    ) -> None:
        org = _make_org_with_config(
            can_manage_child_roles=False,
            can_manage_child_users=False,
        )
        session = _make_session(org)
        service = ManagementConfigService(session=session)

        update_data = MagicMock()
        update_data.model_dump.return_value = {
            "can_manage_child_roles": True,
            "can_manage_child_users": True,
        }

        result = await service.update_management_config(org.id, update_data)

        assert result.organization_id == org.id
        assert org.can_manage_child_roles is True
        assert org.can_manage_child_users is True
        session.flush.assert_awaited()
        assert session.execute.await_count >= 2

    @pytest.mark.asyncio
    async def test_update_management_config_not_found_raises_not_found_error(
        self,
    ) -> None:
        session = _make_session(None)
        service = ManagementConfigService(session=session)
        update_data = MagicMock()
        update_data.model_dump.return_value = {"can_manage_child_roles": True}

        with pytest.raises(NotFoundError, match="Organization"):
            await service.update_management_config(uuid4(), update_data)

    @pytest.mark.asyncio
    async def test_update_management_config_empty_updates_skips_propagation(
        self,
    ) -> None:
        org = _make_org_with_config()
        session = _make_session(org)
        service = ManagementConfigService(session=session)
        update_data = MagicMock()
        update_data.model_dump.return_value = {}

        result = await service.update_management_config(org.id, update_data)

        assert result.organization_id == org.id
        assert session.execute.await_count == 1


class TestPropagateToChildren:
    """Tests for _propagate_to_children method."""

    @pytest.mark.asyncio
    async def test_propagate_with_non_config_fields_skips_update(self) -> None:
        session = _make_session()
        service = ManagementConfigService(session=session)

        await service._propagate_to_children(uuid4(), {"some_unrelated_field": True})

        assert session.execute.await_count == 0
