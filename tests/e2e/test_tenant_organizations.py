"""E2E tests for tenant organization endpoints via real API Gateway.

Verifies /api/v1/organizations/me and /api/v1/organizations/me/management-config.
"""

from collections.abc import Callable

import httpx
import pytest

from tests.e2e.conftest import E2EWorld

pytestmark = pytest.mark.e2e


class TestGetOrganization:
    """Verify tenant users can read their own organization."""

    async def test_admin_can_get_own_org(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_admin")

        response = await client.get("/api/v1/organizations/me")

        assert response.status_code == 200
        body = response.json()
        data = body.get("data", body)
        assert data["id"] == str(e2e_test_world.org_a_id)

    async def test_viewer_can_get_own_org(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_viewer")

        response = await client.get("/api/v1/organizations/me")

        assert response.status_code == 200


class TestUpdateOrganization:
    """Verify admin can update org and viewer cannot."""

    async def test_admin_can_update_own_org(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_admin")

        # Read original value
        original = await client.get("/api/v1/organizations/me")
        original_data = original.json().get("data", original.json())
        original_email = original_data.get("billing_contact_email")

        # Update
        response = await client.patch(
            "/api/v1/organizations/me",
            json={"billing_contact_email": "e2e-updated@development.app.io"},
        )
        assert response.status_code == 200

        # Revert
        await client.patch(
            "/api/v1/organizations/me",
            json={"billing_contact_email": original_email},
        )

    async def test_viewer_cannot_update_org(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_viewer")

        response = await client.patch(
            "/api/v1/organizations/me",
            json={"billing_contact_email": "hacker@test.com"},
        )

        assert response.status_code == 403


class TestManagementConfig:
    """Verify management config read and update."""

    async def test_admin_can_get_management_config(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_admin")

        response = await client.get("/api/v1/organizations/me/management-config")

        assert response.status_code == 200

    async def test_admin_can_update_management_config(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_admin")

        # Read original
        original = await client.get("/api/v1/organizations/me/management-config")
        original_data = original.json().get("data", original.json())
        original_value = original_data.get("can_view_child_dashboard")

        # Update
        response = await client.patch(
            "/api/v1/organizations/me/management-config",
            json={"can_view_child_dashboard": True},
        )
        assert response.status_code == 200

        # Revert
        await client.patch(
            "/api/v1/organizations/me/management-config",
            json={"can_view_child_dashboard": original_value},
        )
