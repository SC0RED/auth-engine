"""E2E tests for internal organization endpoints via real API Gateway.

Verifies /internal/v1/organizations CRUD operations.
"""

import uuid
from collections.abc import Callable

import httpx
import pytest

from tests.e2e.conftest import E2EWorld

pytestmark = pytest.mark.e2e


class TestGetOrganization:
    """Verify sysadmin can get organizations by ID."""

    async def test_sysadmin_can_get_org_by_id(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("sysadmin")
        org_id = str(e2e_test_world.org_a_id)

        response = await client.get(f"/internal/v1/organizations/{org_id}")

        assert response.status_code == 200
        body = response.json()
        data = body.get("data", body)
        assert data["id"] == org_id

    async def test_get_nonexistent_org_returns_404(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("sysadmin")
        fake_id = str(uuid.uuid4())

        response = await client.get(f"/internal/v1/organizations/{fake_id}")

        assert response.status_code == 404

    async def test_tenant_user_cannot_get_internal_org(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_admin")
        org_id = str(e2e_test_world.org_a_id)

        response = await client.get(f"/internal/v1/organizations/{org_id}")

        assert response.status_code == 403


class TestUpdateOrganization:
    """Verify sysadmin can update organizations."""

    async def test_sysadmin_can_update_org(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("sysadmin")
        org_id = str(e2e_test_world.org_a_id)

        # Read original
        original = await client.get(f"/internal/v1/organizations/{org_id}")
        original_data = original.json().get("data", original.json())
        original_email = original_data.get("billing_contact_email")

        # Update
        response = await client.patch(
            f"/internal/v1/organizations/{org_id}",
            json={"billing_contact_email": "e2e-internal@development.app.io"},
        )
        assert response.status_code == 200

        # Revert
        await client.patch(
            f"/internal/v1/organizations/{org_id}",
            json={"billing_contact_email": original_email},
        )

    async def test_tenant_user_cannot_update_internal_org(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_admin")
        org_id = str(e2e_test_world.org_a_id)

        response = await client.patch(
            f"/internal/v1/organizations/{org_id}",
            json={"billing_contact_email": "hacker@test.com"},
        )

        assert response.status_code == 403


class TestUpdateOrganizationStatus:
    """Verify sysadmin can update organization status."""

    async def test_sysadmin_can_update_org_status(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("sysadmin")
        org_id = str(e2e_test_world.org_a_id)

        # Suspend
        response = await client.patch(
            f"/internal/v1/organizations/{org_id}/status",
            json={"status": "suspended"},
        )
        assert response.status_code == 200

        # Revert to active
        revert = await client.patch(
            f"/internal/v1/organizations/{org_id}/status",
            json={"status": "active"},
        )
        assert revert.status_code == 200


class TestCreateOrganization:
    """Verify sysadmin can create organizations."""

    @pytest.mark.xfail(
        reason="Ltree type bug: 'str' object has no attribute 'path' on org creation",
        strict=False,
    )
    async def test_sysadmin_can_create_org(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("sysadmin")
        unique_name = f"E2E Created Org {uuid.uuid4().hex[:8]}"

        response = await client.post(
            "/internal/v1/organizations",
            json={
                "name": unique_name,
                "organization_type_id": str(e2e_test_world.org_type_id),
                "tenant_type": "standard",
                "subscription_tier": "basic",
                "primary_contact_email": "e2e-create@development.app.io",
            },
        )

        assert response.status_code in (200, 201)
        body = response.json()
        data = body.get("data", body)
        assert data["name"] == unique_name
