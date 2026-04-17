"""E2E tests for internal role endpoints via real API Gateway.

Verifies /internal/v1/roles CRUD operations.
"""

import uuid
from collections.abc import Callable

import httpx
import pytest

from tests.e2e.conftest import E2EWorld

pytestmark = pytest.mark.e2e


class TestGetRole:
    """Verify sysadmin can get roles by ID."""

    async def test_sysadmin_can_get_role_by_id(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("sysadmin")
        role_id = str(e2e_test_world.org_a_admin_role_id)

        response = await client.get(f"/internal/v1/roles/{role_id}")

        assert response.status_code == 200
        body = response.json()
        data = body.get("data", body)
        assert data["id"] == role_id

    async def test_get_nonexistent_role_returns_404(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("sysadmin")
        fake_id = str(uuid.uuid4())

        response = await client.get(f"/internal/v1/roles/{fake_id}")

        assert response.status_code == 404


class TestCreateRole:
    """Verify sysadmin can create roles via internal API."""

    async def test_sysadmin_can_create_role(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("sysadmin")
        role_name = f"E2E Internal Role {uuid.uuid4().hex[:8]}"
        org_id = str(e2e_test_world.org_a_id)

        # Create
        create_response = await client.post(
            "/internal/v1/roles",
            params={"organization_id": org_id},
            json={
                "name": role_name,
                "description": "E2E internal test role",
                "permissions": [],
            },
        )
        assert create_response.status_code in (200, 201)
        created_id = create_response.json().get(
            "data",
            create_response.json(),
        )["id"]

        # Cleanup
        await client.delete(f"/internal/v1/roles/{created_id}")


class TestUpdateRole:
    """Verify sysadmin can update roles."""

    async def test_sysadmin_can_update_role(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("sysadmin")
        org_id = str(e2e_test_world.org_a_id)

        # Create disposable role
        create_response = await client.post(
            "/internal/v1/roles",
            params={"organization_id": org_id},
            json={"name": f"E2E Update Target {uuid.uuid4().hex[:8]}", "permissions": []},
        )
        assert create_response.status_code in (200, 201)
        created_id = create_response.json().get(
            "data",
            create_response.json(),
        )["id"]

        # Update
        update_response = await client.patch(
            f"/internal/v1/roles/{created_id}",
            json={"name": f"E2E Updated {uuid.uuid4().hex[:8]}"},
        )
        assert update_response.status_code == 200

        # Cleanup
        await client.delete(f"/internal/v1/roles/{created_id}")


class TestDeleteRole:
    """Verify sysadmin can delete roles."""

    async def test_sysadmin_can_delete_unassigned_role(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("sysadmin")
        org_id = str(e2e_test_world.org_a_id)

        # Create
        create_response = await client.post(
            "/internal/v1/roles",
            params={"organization_id": org_id},
            json={"name": f"E2E Delete Target {uuid.uuid4().hex[:8]}", "permissions": []},
        )
        assert create_response.status_code in (200, 201)
        created_id = create_response.json().get(
            "data",
            create_response.json(),
        )["id"]

        # Delete
        delete_response = await client.delete(f"/internal/v1/roles/{created_id}")
        assert delete_response.status_code in (200, 204)

    async def test_delete_role_assigned_to_users_returns_error(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        """Deleting a role that has users assigned should fail."""
        client = e2e_authenticated_client("sysadmin")
        role_id = str(e2e_test_world.org_a_admin_role_id)

        response = await client.delete(f"/internal/v1/roles/{role_id}")

        assert response.status_code != 204, "Role with users should not be deletable"
