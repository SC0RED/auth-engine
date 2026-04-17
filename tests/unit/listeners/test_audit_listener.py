"""Tests for audit listener Lambda handler."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from src.listeners.audit.handler import (
    _derive_action_from_event,
    _derive_resource_type_from_event,
    _extract_resource_id,
    handler,
)


class TestDeriveActionFromEvent:
    """Test action derivation from event names."""

    @pytest.mark.parametrize(
        ("event_name", "expected_action"),
        [
            ("TenantCreated", "created"),
            ("TenantOnboarded", "onboarded"),
            ("TenantUpdated", "updated"),
            ("TenantSuspended", "suspended"),
            ("UserCreated", "created"),
            ("UserInvited", "invited"),
            ("UserDeactivated", "deactivated"),
            ("RoleCreated", "created"),
            ("RoleUpdated", "updated"),
            ("RoleDeactivated", "deactivated"),
            ("FacilityCreated", "created"),
            ("LoginSuccess", "login_succeeded"),
            ("LoginFailed", "login_failed"),
            ("UserLogout", "logout"),
            ("PasswordChanged", "password_changed"),
        ],
    )
    def test_derive_action_maps_correctly(
        self,
        event_name: str,
        expected_action: str,
    ) -> None:
        """Test that event names map to correct audit actions."""
        assert _derive_action_from_event(event_name) == expected_action

    def test_derive_action_handles_unknown_event(self) -> None:
        """Test that unknown event names return 'unknown' action."""
        assert _derive_action_from_event("UnknownEvent") == "unknown"


class TestDeriveResourceTypeFromEvent:
    """Test resource type derivation from event names."""

    @pytest.mark.parametrize(
        ("event_name", "expected_resource_type"),
        [
            ("TenantCreated", "organization"),
            ("TenantUpdated", "organization"),
            ("UserCreated", "user"),
            ("UserInvited", "user"),
            ("RoleCreated", "role"),
            ("RoleUpdated", "role"),
            ("FacilityCreated", "facility"),
            ("FacilityUpdated", "facility"),
            ("LoginSuccess", "authentication"),
            ("LoginFailed", "authentication"),
            ("PasswordChanged", "authentication"),
        ],
    )
    def test_derive_resource_type_maps_correctly(
        self,
        event_name: str,
        expected_resource_type: str,
    ) -> None:
        """Test that event names map to correct resource types."""
        assert _derive_resource_type_from_event(event_name) == expected_resource_type

    def test_derive_resource_type_handles_unknown_event(self) -> None:
        """Test that unknown event names return 'unknown' resource type."""
        assert _derive_resource_type_from_event("UnknownEvent") == "unknown"


class TestExtractResourceId:
    """Test resource ID extraction from event payloads."""

    def test_extract_resource_id_for_tenant_event(self) -> None:
        """Test resource ID extraction for tenant events."""
        org_id = str(uuid4())
        payload = {"organization_id": org_id, "name": "Test Org"}
        assert _extract_resource_id("TenantCreated", payload) == org_id

    def test_extract_resource_id_for_user_event(self) -> None:
        """Test resource ID extraction for user events."""
        user_id = str(uuid4())
        payload = {"user_id": user_id, "email": "test@example.com"}
        assert _extract_resource_id("UserCreated", payload) == user_id

    def test_extract_resource_id_for_role_event(self) -> None:
        """Test resource ID extraction for role events."""
        role_id = str(uuid4())
        payload = {"role_id": role_id, "name": "Admin"}
        assert _extract_resource_id("RoleCreated", payload) == role_id

    def test_extract_resource_id_for_facility_event(self) -> None:
        """Test resource ID extraction for facility events."""
        facility_id = str(uuid4())
        payload = {"facility_id": facility_id, "name": "HQ"}
        assert _extract_resource_id("FacilityCreated", payload) == facility_id

    def test_extract_resource_id_for_auth_event(self) -> None:
        """Test resource ID extraction for authentication events."""
        user_id = str(uuid4())
        payload = {"user_id": user_id, "ip_address": "192.168.1.1"}
        assert _extract_resource_id("LoginSuccess", payload) == user_id

    def test_extract_resource_id_returns_none_when_missing(self) -> None:
        """Test that missing resource ID returns None."""
        payload = {"name": "Test"}
        assert _extract_resource_id("TenantCreated", payload) is None


class TestAuditListenerHandler:
    """Test audit listener Lambda handler."""

    def test_handler_inserts_audit_log_for_tenant_created(self) -> None:
        """Test audit log insertion for TenantCreated event."""
        event_id = str(uuid4())
        org_id = str(uuid4())
        acted_by = str(uuid4())
        timestamp = datetime.now(UTC).isoformat()

        # EventBridge event envelope structure
        event = {
            "detail": {
                "event_id": event_id,
                "event_name": "TenantCreated",
                "timestamp": timestamp,
                "source": "app-api",
                "payload": {
                    "organization_id": org_id,
                    "name": "Test Organization",
                    "acted_by": acted_by,
                    "ip_address": "192.168.1.1",
                    "user_agent": "Mozilla/5.0",
                },
            }
        }

        mock_session = AsyncMock()
        mock_context = MagicMock()

        with patch("src.listeners.audit.handler.get_listener_session") as mock_get_session:
            mock_get_session.return_value.__aenter__.return_value = mock_session

            # Call the wrapped handler (synchronous entry point)
            handler(event, mock_context)

            # Verify INSERT was called
            mock_session.execute.assert_called_once()
            call_args = mock_session.execute.call_args
            sql_statement = call_args[0][0].text
            params = call_args[0][1]

            # Verify SQL contains correct table and columns
            assert "INSERT INTO audit_log" in sql_statement
            assert "actor_type" in sql_statement
            assert "resource_type" in sql_statement

            # Verify parameter mapping
            assert params["request_id"] == event_id
            assert params["organization_id"] == org_id
            assert params["actor_type"] == "USER"
            assert params["actor_id"] == acted_by
            assert params["action"] == "created"
            assert params["resource_type"] == "organization"
            assert params["resource_id"] == org_id
            assert params["ip_address"] == "192.168.1.1"
            assert params["user_agent"] == "Mozilla/5.0"
            assert params["changes"] == json.dumps(event["detail"]["payload"])

    def test_handler_sets_actor_type_system_when_no_acted_by(self) -> None:
        """Test that actor_type is SYSTEM when acted_by is not present."""
        event = {
            "detail": {
                "event_id": str(uuid4()),
                "event_name": "TenantCreated",
                "timestamp": datetime.now(UTC).isoformat(),
                "source": "app-api",
                "payload": {
                    "organization_id": str(uuid4()),
                    "name": "Test Organization",
                    # No acted_by field
                },
            }
        }

        mock_session = AsyncMock()
        mock_context = MagicMock()

        with patch("src.listeners.audit.handler.get_listener_session") as mock_get_session:
            mock_get_session.return_value.__aenter__.return_value = mock_session

            handler(event, mock_context)

            call_args = mock_session.execute.call_args
            params = call_args[0][1]

            assert params["actor_type"] == "SYSTEM"
            assert params["actor_id"] is None

    def test_handler_maps_user_event_correctly(self) -> None:
        """Test audit log mapping for user events."""
        user_id = str(uuid4())
        event = {
            "detail": {
                "event_id": str(uuid4()),
                "event_name": "UserInvited",
                "timestamp": datetime.now(UTC).isoformat(),
                "source": "app-api",
                "payload": {
                    "user_id": user_id,
                    "email": "test@example.com",
                    "organization_id": str(uuid4()),
                    "acted_by": str(uuid4()),
                },
            }
        }

        mock_session = AsyncMock()
        mock_context = MagicMock()

        with patch("src.listeners.audit.handler.get_listener_session") as mock_get_session:
            mock_get_session.return_value.__aenter__.return_value = mock_session

            handler(event, mock_context)

            call_args = mock_session.execute.call_args
            params = call_args[0][1]

            assert params["action"] == "invited"
            assert params["resource_type"] == "user"
            assert params["resource_id"] == user_id

    def test_handler_maps_auth_event_correctly(self) -> None:
        """Test audit log mapping for authentication events."""
        user_id = str(uuid4())
        event = {
            "detail": {
                "event_id": str(uuid4()),
                "event_name": "LoginSuccess",
                "timestamp": datetime.now(UTC).isoformat(),
                "source": "app-api",
                "payload": {
                    "user_id": user_id,
                    "ip_address": "10.0.0.1",
                    "user_agent": "Chrome/90",
                },
            }
        }

        mock_session = AsyncMock()
        mock_context = MagicMock()

        with patch("src.listeners.audit.handler.get_listener_session") as mock_get_session:
            mock_get_session.return_value.__aenter__.return_value = mock_session

            handler(event, mock_context)

            call_args = mock_session.execute.call_args
            params = call_args[0][1]

            assert params["action"] == "login_succeeded"
            assert params["resource_type"] == "authentication"
            assert params["resource_id"] == user_id

    def test_handler_never_raises_on_database_error(self) -> None:
        """Test that handler logs errors but does not raise."""
        event = {
            "detail": {
                "event_id": str(uuid4()),
                "event_name": "TenantCreated",
                "timestamp": datetime.now(UTC).isoformat(),
                "payload": {"organization_id": str(uuid4())},
            }
        }

        mock_session = AsyncMock()
        mock_session.execute.side_effect = Exception("Database connection failed")
        mock_context = MagicMock()

        with (
            patch("src.listeners.audit.handler.get_listener_session") as mock_get_session,
            patch("src.listeners.audit.handler.logger") as mock_logger,
        ):
            mock_get_session.return_value.__aenter__.return_value = mock_session

            # Should not raise
            handler(event, mock_context)

            # Should log error
            mock_logger.error.assert_called_once()
            error_call = mock_logger.error.call_args
            assert "Failed to record audit log" in error_call[0][0]

    def test_handler_handles_invalid_timestamp_gracefully(self) -> None:
        """Test that handler uses current time when timestamp is invalid."""
        event = {
            "detail": {
                "event_id": str(uuid4()),
                "event_name": "TenantCreated",
                "timestamp": "invalid-timestamp",
                "payload": {
                    "organization_id": str(uuid4()),
                    "acted_by": str(uuid4()),
                },
            }
        }

        mock_session = AsyncMock()
        mock_context = MagicMock()

        with patch("src.listeners.audit.handler.get_listener_session") as mock_get_session:
            mock_get_session.return_value.__aenter__.return_value = mock_session

            handler(event, mock_context)

            # Verify handler executed without error
            mock_session.execute.assert_called_once()

            # Verify timestamp was set (will be current time)
            call_args = mock_session.execute.call_args
            params = call_args[0][1]
            assert params["timestamp"] is not None
            assert isinstance(params["timestamp"], datetime)
