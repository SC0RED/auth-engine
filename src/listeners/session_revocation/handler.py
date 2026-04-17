"""Session revocation listener Lambda handler.

Subscribes to user and tenant deactivation events, revoking all active
Cognito sessions to immediately terminate user access.

Handles:
- UserDeactivated: Global sign-out for the deactivated user
- UserLogout: Global sign-out for the user's session
- TenantSuspended: Global sign-out for all users in the tenant
- TenantChurned: Global sign-out for all users in the tenant

Usage:
    This is the entry point for the Lambda function. The Lambda configuration
    should set:
    - Handler: src.listeners.session_revocation.handler.handler
    - COGNITO_USER_POOL_ID: Cognito User Pool ID for global sign-out
    - DATABASE_SECRET_ARN: Connection string for user lookups
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING, Any

from sqlalchemy import text

from src.core.events.listener import create_listener_handler
from src.listeners.shared.database import get_listener_session
from src.logging import get_logger
from src.user_management.events import catalog
from src.user_management.services.cognito_service import CognitoService

if TYPE_CHECKING:
    from src.logging.adapters.lambda_adapter import LambdaContext

logger = get_logger(__name__)


# Event types that trigger session revocation (from catalog)
REVOCATION_EVENTS = {
    catalog.USER_DEACTIVATED,
    catalog.USER_LOGOUT,
    catalog.TENANT_SUSPENDED,
    catalog.TENANT_CHURNED,
}


def _build_cognito_service() -> CognitoService:
    """Build a CognitoService from environment variables.

    Returns:
        Configured CognitoService instance.
    """
    return CognitoService(
        user_pool_id=os.environ["COGNITO_USER_POOL_ID"],
        client_id="",
    )


@create_listener_handler(service_name="session-revocation")
async def handler(event_detail: dict[str, Any], _context: LambdaContext) -> None:
    """Process session revocation events.

    Revokes Cognito sessions for affected users based on event type.

    Args:
        event_detail: EventBridge event detail (contains the envelope).
        _context: Lambda context object.

    Raises:
        Exception: On Cognito/database errors (EventBridge will retry).
    """
    event_name = event_detail.get("event_name", "unknown")
    payload = event_detail.get("payload", {})

    if event_name not in REVOCATION_EVENTS:
        logger.debug(f"Skipping session revocation for event {event_name}")
        return

    user_id = payload.get("user_id")
    organization_id = payload.get("organization_id")

    if event_name in {catalog.USER_DEACTIVATED, catalog.USER_LOGOUT}:
        if not user_id:
            logger.warning(
                f"No user_id in {event_name} event",
                extra={"extra_fields": {"event_name": event_name}},
            )
            return

        cognito = _build_cognito_service()
        revoked_count = await revoke_user_sessions(user_id, cognito)
        logger.info(
            f"Revoked Cognito sessions for user {user_id}",
            extra={
                "extra_fields": {
                    "event_name": event_name,
                    "user_id": user_id,
                    "revoked_count": revoked_count,
                },
            },
        )

    elif event_name in {catalog.TENANT_SUSPENDED, catalog.TENANT_CHURNED}:
        if not organization_id:
            logger.warning(
                f"No organization_id in {event_name} event",
                extra={"extra_fields": {"event_name": event_name}},
            )
            return

        cognito = _build_cognito_service()
        revoked_count = await revoke_organization_sessions(organization_id, cognito)
        logger.info(
            f"Revoked Cognito sessions for {revoked_count} users in org {organization_id}",
            extra={
                "extra_fields": {
                    "event_name": event_name,
                    "organization_id": organization_id,
                    "revoked_count": revoked_count,
                },
            },
        )


async def revoke_user_sessions(user_id: str, cognito: CognitoService) -> int:
    """Revoke all Cognito sessions for a user.

    Args:
        user_id: UUID of the user.
        cognito: CognitoService instance.

    Returns:
        Number of users whose sessions were revoked (0 or 1).
    """
    async with get_listener_session() as session:
        result = await session.execute(
            text("SELECT username FROM users WHERE id = :user_id"),
            {"user_id": user_id},
        )
        row = result.fetchone()

    if row is None:
        logger.warning(f"User {user_id} not found for session revocation")
        return 0

    username = row[0]
    await cognito.admin_user_global_sign_out(username=username)
    return 1


async def revoke_organization_sessions(
    organization_id: str,
    cognito: CognitoService,
) -> int:
    """Revoke all Cognito sessions for all users in an organization.

    Args:
        organization_id: UUID of the organization.
        cognito: CognitoService instance.

    Returns:
        Number of users whose sessions were revoked.
    """
    async with get_listener_session() as session:
        result = await session.execute(
            text(
                "SELECT username FROM users"
                " WHERE organization_id = :organization_id AND is_active = true"
            ),
            {"organization_id": organization_id},
        )
        rows = result.fetchall()

    revoked_count = 0
    for row in rows:
        username = row[0]
        await cognito.admin_user_global_sign_out(username=username)
        revoked_count += 1

    return revoked_count
