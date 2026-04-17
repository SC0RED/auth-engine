"""E2E tests for the email listener Lambda.

Verifies that email-triggering events cause SES sends via the full chain:
API call → EventBridge → Email Lambda → SES send.

Email delivery is verified via SES get_send_statistics(). When the send count
does not increase, the test fetches recent ERROR logs from the email Lambda's
CloudWatch log group and includes them in the assertion message.
"""

import asyncio
import uuid
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from tests.e2e.conftest import CognitoTestUser, E2EWorld, fetch_recent_lambda_errors

pytestmark = pytest.mark.e2e

_EMAIL_LAMBDA_NAME = "app-development-email"


def _get_ses_send_count(ses_client: Any) -> int:
    """Return total SES delivery attempts from send statistics."""
    stats = ses_client.get_send_statistics()
    return sum(dp["DeliveryAttempts"] for dp in stats["SendDataPoints"])


def _build_error_message(
    context: str,
    logs_client: Any,
) -> str:
    """Build an assertion message with recent Lambda errors."""
    errors = fetch_recent_lambda_errors(logs_client, _EMAIL_LAMBDA_NAME)
    message = f"SES send count did not increase after {context}."
    if errors:
        error_details = "\n  ".join(errors[:5])
        message += f"\n\nRecent email Lambda errors:\n  {error_details}"
    else:
        message += (
            "\n\nNo recent errors in Lambda logs. The event may not have reached the email Lambda."
        )
    return message


class TestEmailListenerSends:
    """Verify email-triggering events result in SES sends."""

    async def test_org_suspend_sends_email(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
        ses_client: Any,
        logs_client: Any,
        poll_until: Callable,
    ) -> None:
        """Suspend an org and verify SES send count increases."""
        client = e2e_authenticated_client("sysadmin")
        org_id = str(e2e_test_world.org_a_id)

        before_count = _get_ses_send_count(ses_client)

        # Suspend org (triggers TENANT_SUSPENDED → email listener)
        response = await client.patch(
            f"/internal/v1/organizations/{org_id}/status",
            json={"status": "suspended"},
        )
        assert response.status_code == 200

        # Poll for SES send count to increase
        async def check_ses_count() -> int | None:
            current = _get_ses_send_count(ses_client)
            return current if current > before_count else None

        try:
            result = await poll_until(check_ses_count, timeout=60)
        finally:
            # Revert org to active regardless of poll outcome
            revert = await client.patch(
                f"/internal/v1/organizations/{org_id}/status",
                json={"status": "active"},
            )
            assert revert.status_code == 200

        assert result is not None, _build_error_message(
            "org suspension",
            logs_client,
        )

    async def test_password_reset_request_sends_email(
        self,
        e2e_client: httpx.AsyncClient,
        e2e_cognito_test_users: dict[str, CognitoTestUser],
        ses_client: Any,
        logs_client: Any,
        poll_until: Callable,
    ) -> None:
        """Request password reset and verify SES send count increases."""
        test_user = e2e_cognito_test_users["org_a_viewer"]

        before_count = _get_ses_send_count(ses_client)

        # Request password reset (triggers PASSWORD_RESET_REQUESTED → email)
        response = await e2e_client.post(
            "/auth/password/reset-request",
            json={"email": test_user.email},
        )
        assert response.status_code == 200

        # Poll for SES send count to increase
        async def check_ses_count() -> int | None:
            current = _get_ses_send_count(ses_client)
            return current if current > before_count else None

        result = await poll_until(check_ses_count, timeout=60)
        assert result is not None, _build_error_message(
            "password reset request",
            logs_client,
        )

    async def test_user_invited_sends_email(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
        ses_client: Any,
        logs_client: Any,
        poll_until: Callable,
    ) -> None:
        """Invite a user and verify SES send count increases."""
        client = e2e_authenticated_client("sysadmin")
        run_id = uuid.uuid4().hex[:8]
        invite_email = f"e2e-invite-{run_id}@development.app.io"

        before_count = _get_ses_send_count(ses_client)

        # Invite user (triggers USER_INVITED → email listener)
        response = await client.post(
            "/internal/v1/users/invite",
            params={"organization_id": str(e2e_test_world.org_a_id)},
            json={
                "email": invite_email,
                "username": f"e2e-invite-{run_id}",
                "name": f"E2E Invite Target {run_id}",
                "role_id": str(e2e_test_world.org_a_viewer_role_id),
            },
        )
        assert response.status_code in (200, 201)

        # Poll for SES send count to increase
        async def check_ses_count() -> int | None:
            current = _get_ses_send_count(ses_client)
            return current if current > before_count else None

        result = await poll_until(check_ses_count, timeout=60)
        assert result is not None, _build_error_message(
            "user invitation",
            logs_client,
        )

    async def test_no_email_for_non_email_event(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
        ses_client: Any,
    ) -> None:
        """Update a facility name (non-email event) and verify no email sent."""
        client = e2e_authenticated_client("org_a_admin")
        facility_id = str(e2e_test_world.org_a_facility_id)

        # Read original name for revert
        original = await client.get(f"/api/v1/facilities/{facility_id}")
        original_name = original.json()["data"]["name"]

        # Wait for SES count to stabilize (previous test emails to drain)
        first = _get_ses_send_count(ses_client)
        await asyncio.sleep(15)
        second = _get_ses_send_count(ses_client)
        if second != first:
            # Still changing — wait another cycle
            await asyncio.sleep(15)
            second = _get_ses_send_count(ses_client)

        before_count = second

        # Update facility (triggers FACILITY_UPDATED — NOT in email events)
        response = await client.patch(
            f"/api/v1/facilities/{facility_id}",
            json={"name": "E2E Email Negative Test"},
        )
        assert response.status_code == 200

        # Wait a reasonable amount of time for any potential email
        await asyncio.sleep(15)

        after_count = _get_ses_send_count(ses_client)

        # Revert facility name
        await client.patch(
            f"/api/v1/facilities/{facility_id}",
            json={"name": original_name},
        )

        assert after_count <= before_count, (
            f"SES send count increased ({before_count} → {after_count}) for a non-email event"
        )
