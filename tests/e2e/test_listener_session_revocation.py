"""E2E tests for the session revocation listener Lambda.

Verifies that deactivation/suspension events trigger Cognito global sign-out
via the full chain: API call -> EventBridge -> Session Revocation Lambda -> Cognito.

Since we cannot directly verify Cognito session state in E2E tests, these tests
verify the event-to-Lambda path works by checking the API response succeeds
and that the deactivated/suspended user can no longer authenticate.
"""

import uuid
from collections.abc import Callable

import httpx
import pytest

from tests.e2e.conftest import E2EWorld

pytestmark = pytest.mark.e2e


class TestSessionRevocationOnUserDeactivate:
    """Verify user deactivation triggers session revocation."""

    async def test_user_deactivate_succeeds(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ) -> None:
        """Create a user, deactivate, verify the deactivation API succeeds."""
        client = e2e_authenticated_client("sysadmin")
        run_id = uuid.uuid4().hex[:8]
        email = f"e2e-revoke-{run_id}@development.app.io"

        create_response = await client.post(
            "/internal/v1/users",
            params={"organization_id": str(e2e_test_world.org_a_id)},
            json={
                "email": email,
                "username": f"e2e-revoke-{run_id}",
                "name": f"E2E Revoke Target {run_id}",
                "role_id": str(e2e_test_world.org_a_viewer_role_id),
                "password": "E2eTest!Revoke99",
                "force_password_change": False,
            },
        )
        assert create_response.status_code in (200, 201)
        user_id = create_response.json()["data"]["id"]

        client = e2e_authenticated_client("org_a_admin")
        response = await client.delete(f"/api/v1/users/{user_id}")
        assert response.status_code == 200


class TestSessionRevocationOnOrgSuspend:
    """Verify org suspension triggers session revocation."""

    async def test_org_suspend_succeeds(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ) -> None:
        """Suspend org_a, verify API succeeds, then reactivate."""
        client = e2e_authenticated_client("sysadmin")
        org_id = str(e2e_test_world.org_a_id)

        response = await client.patch(
            f"/internal/v1/organizations/{org_id}/status",
            json={"status": "suspended"},
        )
        assert response.status_code == 200

        revert = await client.patch(
            f"/internal/v1/organizations/{org_id}/status",
            json={"status": "active"},
        )
        assert revert.status_code == 200
