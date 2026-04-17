"""Tests for session revocation listener Lambda handler."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from src.listeners.session_revocation.handler import (
    handler,
    revoke_organization_sessions,
    revoke_user_sessions,
)
from src.user_management.events import catalog


class TestSessionRevocationHandler:
    """Test session revocation Lambda handler routing and processing."""

    def _build_event(
        self,
        event_name: str,
        payload: dict,
    ) -> dict:
        """Build an EventBridge event envelope."""
        return {
            "detail": {
                "event_id": str(uuid4()),
                "event_name": event_name,
                "timestamp": "2025-01-01T00:00:00+00:00",
                "source": "app-api",
                "payload": payload,
            },
        }

    def test_handler_skips_non_revocation_event(self) -> None:
        """Test that non-revocation events are skipped."""
        event = self._build_event(
            event_name="TenantCreated",
            payload={"organization_id": str(uuid4())},
        )

        mock_context = MagicMock()

        with patch(
            "src.listeners.session_revocation.handler.get_listener_session",
        ) as mock_get_session:
            handler(event, mock_context)
            mock_get_session.assert_not_called()

    def test_handler_calls_revoke_for_user_deactivated(self) -> None:
        """Test that UserDeactivated triggers user session revocation."""
        user_id = str(uuid4())
        event = self._build_event(
            event_name=catalog.USER_DEACTIVATED,
            payload={"user_id": user_id, "organization_id": str(uuid4())},
        )

        mock_session = AsyncMock()
        mock_row = MagicMock()
        mock_row.__getitem__ = MagicMock(return_value="testuser")
        mock_result = MagicMock()
        mock_result.fetchone.return_value = mock_row
        mock_session.execute.return_value = mock_result
        mock_context = MagicMock()

        with (
            patch(
                "src.listeners.session_revocation.handler.get_listener_session",
            ) as mock_get_session,
            patch(
                "src.listeners.session_revocation.handler._build_cognito_service",
            ) as mock_build_cognito,
        ):
            mock_get_session.return_value.__aenter__.return_value = mock_session
            mock_cognito = AsyncMock()
            mock_build_cognito.return_value = mock_cognito

            handler(event, mock_context)

            mock_cognito.admin_user_global_sign_out.assert_awaited_once_with(
                username="testuser",
            )

    def test_handler_calls_revoke_for_user_logout(self) -> None:
        """Test that UserLogout triggers user session revocation."""
        user_id = str(uuid4())
        event = self._build_event(
            event_name=catalog.USER_LOGOUT,
            payload={"user_id": user_id},
        )

        mock_session = AsyncMock()
        mock_row = MagicMock()
        mock_row.__getitem__ = MagicMock(return_value="logoutuser")
        mock_result = MagicMock()
        mock_result.fetchone.return_value = mock_row
        mock_session.execute.return_value = mock_result
        mock_context = MagicMock()

        with (
            patch(
                "src.listeners.session_revocation.handler.get_listener_session",
            ) as mock_get_session,
            patch(
                "src.listeners.session_revocation.handler._build_cognito_service",
            ) as mock_build_cognito,
        ):
            mock_get_session.return_value.__aenter__.return_value = mock_session
            mock_cognito = AsyncMock()
            mock_build_cognito.return_value = mock_cognito

            handler(event, mock_context)

            mock_cognito.admin_user_global_sign_out.assert_awaited_once()

    def test_handler_warns_when_user_id_missing(self) -> None:
        """Test that missing user_id logs warning and returns early."""
        event = self._build_event(
            event_name=catalog.USER_DEACTIVATED,
            payload={"organization_id": str(uuid4())},
        )

        mock_context = MagicMock()

        with (
            patch(
                "src.listeners.session_revocation.handler.get_listener_session",
            ) as mock_get_session,
            patch(
                "src.listeners.session_revocation.handler.logger",
            ) as mock_logger,
        ):
            handler(event, mock_context)

            mock_logger.warning.assert_called_once()
            assert "No user_id" in mock_logger.warning.call_args[0][0]
            mock_get_session.assert_not_called()

    def test_handler_calls_revoke_for_tenant_suspended(self) -> None:
        """Test that TenantSuspended triggers organization session revocation."""
        organization_id = str(uuid4())
        event = self._build_event(
            event_name=catalog.TENANT_SUSPENDED,
            payload={
                "organization_id": organization_id,
                "email": "admin@example.com",
            },
        )

        mock_session = AsyncMock()
        mock_rows = [MagicMock(), MagicMock()]
        mock_rows[0].__getitem__ = MagicMock(return_value="user1")
        mock_rows[1].__getitem__ = MagicMock(return_value="user2")
        mock_result = MagicMock()
        mock_result.fetchall.return_value = mock_rows
        mock_session.execute.return_value = mock_result
        mock_context = MagicMock()

        with (
            patch(
                "src.listeners.session_revocation.handler.get_listener_session",
            ) as mock_get_session,
            patch(
                "src.listeners.session_revocation.handler._build_cognito_service",
            ) as mock_build_cognito,
        ):
            mock_get_session.return_value.__aenter__.return_value = mock_session
            mock_cognito = AsyncMock()
            mock_build_cognito.return_value = mock_cognito

            handler(event, mock_context)

            assert mock_cognito.admin_user_global_sign_out.await_count == 2

    def test_handler_calls_revoke_for_tenant_churned(self) -> None:
        """Test that TenantChurned triggers organization session revocation."""
        organization_id = str(uuid4())
        event = self._build_event(
            event_name=catalog.TENANT_CHURNED,
            payload={
                "organization_id": organization_id,
                "email": "admin@example.com",
            },
        )

        mock_session = AsyncMock()
        mock_row = MagicMock()
        mock_row.__getitem__ = MagicMock(return_value="user1")
        mock_result = MagicMock()
        mock_result.fetchall.return_value = [mock_row]
        mock_session.execute.return_value = mock_result
        mock_context = MagicMock()

        with (
            patch(
                "src.listeners.session_revocation.handler.get_listener_session",
            ) as mock_get_session,
            patch(
                "src.listeners.session_revocation.handler._build_cognito_service",
            ) as mock_build_cognito,
        ):
            mock_get_session.return_value.__aenter__.return_value = mock_session
            mock_cognito = AsyncMock()
            mock_build_cognito.return_value = mock_cognito

            handler(event, mock_context)

            mock_cognito.admin_user_global_sign_out.assert_awaited_once()

    def test_handler_warns_when_organization_id_missing(self) -> None:
        """Test that missing organization_id logs warning and returns early."""
        event = self._build_event(
            event_name=catalog.TENANT_SUSPENDED,
            payload={"email": "admin@example.com"},
        )

        mock_context = MagicMock()

        with (
            patch(
                "src.listeners.session_revocation.handler.get_listener_session",
            ) as mock_get_session,
            patch(
                "src.listeners.session_revocation.handler.logger",
            ) as mock_logger,
        ):
            handler(event, mock_context)

            mock_logger.warning.assert_called_once()
            assert "No organization_id" in mock_logger.warning.call_args[0][0]
            mock_get_session.assert_not_called()


class TestRevokeUserSessions:
    """Test revoke_user_sessions Cognito calls."""

    @pytest.mark.asyncio
    async def test_revoke_user_sessions_calls_cognito(self) -> None:
        """Test that revoke_user_sessions looks up username and calls Cognito."""
        user_id = str(uuid4())
        mock_cognito = AsyncMock()

        mock_session = AsyncMock()
        mock_row = MagicMock()
        mock_row.__getitem__ = MagicMock(return_value="testuser")
        mock_result = MagicMock()
        mock_result.fetchone.return_value = mock_row
        mock_session.execute.return_value = mock_result

        with patch(
            "src.listeners.session_revocation.handler.get_listener_session",
        ) as mock_get_session:
            mock_get_session.return_value.__aenter__.return_value = mock_session

            result = await revoke_user_sessions(user_id, mock_cognito)

            assert result == 1
            mock_cognito.admin_user_global_sign_out.assert_awaited_once_with(
                username="testuser",
            )

    @pytest.mark.asyncio
    async def test_revoke_user_sessions_returns_zero_when_not_found(self) -> None:
        """Test that revoke_user_sessions returns 0 when user not found."""
        user_id = str(uuid4())
        mock_cognito = AsyncMock()

        mock_session = AsyncMock()
        mock_result = MagicMock()
        mock_result.fetchone.return_value = None
        mock_session.execute.return_value = mock_result

        with patch(
            "src.listeners.session_revocation.handler.get_listener_session",
        ) as mock_get_session:
            mock_get_session.return_value.__aenter__.return_value = mock_session

            result = await revoke_user_sessions(user_id, mock_cognito)

            assert result == 0
            mock_cognito.admin_user_global_sign_out.assert_not_awaited()


class TestRevokeOrganizationSessions:
    """Test revoke_organization_sessions Cognito calls."""

    @pytest.mark.asyncio
    async def test_revoke_organization_sessions_calls_cognito_for_each_user(self) -> None:
        """Test that revoke_organization_sessions signs out all org users."""
        organization_id = str(uuid4())
        mock_cognito = AsyncMock()

        mock_session = AsyncMock()
        mock_rows = [MagicMock(), MagicMock(), MagicMock()]
        for index, username in enumerate(["user1", "user2", "user3"]):
            mock_rows[index].__getitem__ = MagicMock(return_value=username)
        mock_result = MagicMock()
        mock_result.fetchall.return_value = mock_rows
        mock_session.execute.return_value = mock_result

        with patch(
            "src.listeners.session_revocation.handler.get_listener_session",
        ) as mock_get_session:
            mock_get_session.return_value.__aenter__.return_value = mock_session

            result = await revoke_organization_sessions(organization_id, mock_cognito)

            assert result == 3
            assert mock_cognito.admin_user_global_sign_out.await_count == 3

    @pytest.mark.asyncio
    async def test_revoke_organization_sessions_returns_zero_on_no_users(self) -> None:
        """Test that revoke_organization_sessions returns 0 when no users."""
        organization_id = str(uuid4())
        mock_cognito = AsyncMock()

        mock_session = AsyncMock()
        mock_result = MagicMock()
        mock_result.fetchall.return_value = []
        mock_session.execute.return_value = mock_result

        with patch(
            "src.listeners.session_revocation.handler.get_listener_session",
        ) as mock_get_session:
            mock_get_session.return_value.__aenter__.return_value = mock_session

            result = await revoke_organization_sessions(organization_id, mock_cognito)

            assert result == 0
            mock_cognito.admin_user_global_sign_out.assert_not_awaited()
