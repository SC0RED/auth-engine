"""Audit listener Lambda handler.

Subscribes to ALL events and logs them to the audit_log table for
compliance and security monitoring.

The audit listener never raises exceptions - it logs errors but does not
block other listeners from processing the event.

Usage:
    This is the entry point for the Lambda function. The Lambda configuration
    should set:
    - Handler: src.listeners.audit.handler.handler
    - DATABASE_URL: Connection string with audit_user credentials
"""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import text

from src.core.events.listener import create_listener_handler
from src.listeners.shared.database import get_listener_session
from src.logging import get_logger

if TYPE_CHECKING:
    from src.logging.adapters.lambda_adapter import LambdaContext

logger = get_logger(__name__)


def _derive_action_from_event(event_name: str) -> str:
    """Derive audit action from event name.

    Maps event names like 'TenantCreated', 'UserUpdated' to audit actions.

    Args:
        event_name: The event name from the event envelope.

    Returns:
        Audit action string (e.g., 'created', 'updated', 'suspended').
    """
    # Map specific events to actions
    event_to_action = {
        "TenantCreated": "created",
        "TenantOnboarded": "onboarded",
        "TenantUpdated": "updated",
        "TenantSuspended": "suspended",
        "TenantChurned": "churned",
        "TenantReactivated": "reactivated",
        "UserCreated": "created",
        "UserInvited": "invited",
        "UserDeactivated": "deactivated",
        "UserUpdated": "updated",
        "RoleCreated": "created",
        "RoleUpdated": "updated",
        "RoleDeactivated": "deactivated",
        "FacilityCreated": "created",
        "FacilityUpdated": "updated",
        "FacilityDeactivated": "deactivated",
        "LoginSuccess": "login_succeeded",
        "LoginFailed": "login_failed",
        "UserLogout": "logout",
        "PasswordChanged": "password_changed",
        "PasswordResetRequested": "password_reset_requested",
    }

    return event_to_action.get(event_name, "unknown")


def _derive_resource_type_from_event(event_name: str) -> str:
    """Derive resource type from event name.

    Maps event names to resource types for audit logging.

    Args:
        event_name: The event name from the event envelope.

    Returns:
        Resource type string (e.g., 'organization', 'user', 'role').
    """
    if event_name.startswith("Tenant"):
        return "organization"
    if event_name.startswith("User"):
        return "user"
    if event_name.startswith("Role"):
        return "role"
    if event_name.startswith("Facility"):
        return "facility"
    if event_name in (
        "LoginSuccess",
        "LoginFailed",
        "UserLogout",
        "PasswordChanged",
        "PasswordResetRequested",
    ):
        return "authentication"

    return "unknown"


def _extract_resource_id(event_name: str, payload: dict[str, Any]) -> str | None:
    """Extract the primary resource ID from the event payload.

    Args:
        event_name: The event name to determine which ID field to extract.
        payload: The event payload containing entity IDs.

    Returns:
        The resource ID as a string, or None if not found.
    """
    # Map event types to their primary resource ID fields
    if event_name.startswith("Tenant"):
        return payload.get("organization_id")
    if event_name.startswith("User"):
        return payload.get("user_id")
    if event_name.startswith("Role"):
        return payload.get("role_id")
    if event_name.startswith("Facility"):
        return payload.get("facility_id")
    if event_name in ("LoginSuccess", "LoginFailed", "UserLogout"):
        return payload.get("user_id")

    return None


@create_listener_handler(service_name="audit")
async def handler(event_detail: dict[str, Any], _context: LambdaContext) -> None:
    """Process audit events.

    Extracts event envelope fields and inserts a row into the audit_log table.
    This listener subscribes to ALL events for comprehensive audit trails.

    Maps event data to the audit_log schema:
    - event_id → request_id
    - event_name → action (derived)
    - event_name → resource_type (derived)
    - payload → changes (full payload as JSONB)
    - payload.acted_by → actor_id
    - payload.organization_id → organization_id

    Args:
        event_detail: EventBridge event detail (contains the envelope).
        _context: Lambda context object.

    Note:
        This handler never raises exceptions. Errors are logged but do not
        prevent other listeners from processing the event.
    """
    try:
        # Extract event envelope fields
        event_id = event_detail.get("event_id", str(uuid.uuid4()))
        event_name = event_detail.get("event_name", "unknown")
        event_timestamp_string = event_detail.get("timestamp", datetime.now(UTC).isoformat())
        payload = event_detail.get("payload", {})

        # Parse timestamp
        try:
            event_timestamp = datetime.fromisoformat(event_timestamp_string.replace("Z", "+00:00"))
        except (ValueError, AttributeError):
            event_timestamp = datetime.now(UTC)

        # Extract audit metadata from payload
        organization_id = payload.get("organization_id")
        acted_by = payload.get("acted_by")  # User ID who triggered the action
        ip_address = payload.get("ip_address")
        user_agent = payload.get("user_agent")

        # Derive audit fields from event
        action = _derive_action_from_event(event_name)
        resource_type = _derive_resource_type_from_event(event_name)
        resource_id = _extract_resource_id(event_name, payload)

        # Determine actor type
        actor_type = "USER" if acted_by else "SYSTEM"

        # Insert into audit_log table
        async with get_listener_session() as session:
            await session.execute(
                text(
                    """
                    INSERT INTO audit_log (
                        id, timestamp, organization_id,
                        actor_type, actor_id, actor_label,
                        action, resource_type, resource_id,
                        changes, request_id, ip_address, user_agent
                    ) VALUES (
                        :id, :timestamp, :organization_id,
                        :actor_type, :actor_id, :actor_label,
                        :action, :resource_type, :resource_id,
                        CAST(:changes AS jsonb), :request_id, :ip_address, :user_agent
                    )
                    """
                ),
                {
                    "id": str(uuid.uuid4()),
                    "timestamp": event_timestamp,
                    "organization_id": organization_id,
                    "actor_type": actor_type,
                    "actor_id": acted_by,
                    "actor_label": None,  # Can be enriched later with user lookup
                    "action": action,
                    "resource_type": resource_type,
                    "resource_id": resource_id,
                    "changes": json.dumps(payload),  # Serialize for text() SQL
                    "request_id": event_id,  # Use event_id as correlation ID
                    "ip_address": ip_address,
                    "user_agent": user_agent,
                },
            )

        logger.info(
            f"Audit log recorded for {event_name}",
            extra={
                "extra_fields": {
                    "event_id": event_id,
                    "event_name": event_name,
                    "action": action,
                    "resource_type": resource_type,
                    "organization_id": organization_id,
                },
            },
        )

    except Exception as error:
        # Log the error but DO NOT raise
        # Audit failures should not block other listeners
        logger.error(
            f"Failed to record audit log: {error!s}",
            exc_info=True,
            extra={
                "extra_fields": {
                    "event_id": event_detail.get("event_id", "unknown"),
                    "event_name": event_detail.get("event_name", "unknown"),
                    "error_type": type(error).__name__,
                },
            },
        )
