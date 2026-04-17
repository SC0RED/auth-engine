"""E2E tests for tenant role endpoints via real API Gateway.

Verifies /api/v1/roles CRUD operations beyond what test_cross_tenant_isolation covers.
"""

import uuid
from collections.abc import Callable

import httpx
import pytest

from tests.e2e.conftest import E2EWorld

pytestmark = pytest.mark.e2e


class TestCreateRole:
    """Verify admin can create roles via tenant API."""

    async def test_admin_can_create_role(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_admin")
        role_name = f"E2E Test Role {uuid.uuid4().hex[:8]}"

        # Create
        create_response = await client.post(
            "/api/v1/roles",
            json={
                "name": role_name,
                "description": "E2E test role",
                "permissions": [
                    {
                        "screen_code": "tenant_users",
                        "can_view": True,
                        "can_create": False,
                        "can_edit": False,
                        "can_delete": False,
                    },
                ],
            },
        )
        assert create_response.status_code in (200, 201)
        created_id = create_response.json().get(
            "data",
            create_response.json(),
        )["id"]

        # Clean up the created role
        delete_response = await client.delete(f"/api/v1/roles/{created_id}")
        assert delete_response.status_code in (200, 204)


class TestRoleCrud:
    """Verify get, update, and delete for roles."""

    async def test_admin_can_get_role_by_id(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_admin")
        role_id = str(e2e_test_world.org_a_admin_role_id)

        response = await client.get(f"/api/v1/roles/{role_id}")

        assert response.status_code == 200
        body = response.json()
        data = body.get("data", body)
        assert data["id"] == role_id
        assert data["name"] == e2e_test_world.org_a_admin_role_name

    async def test_admin_can_update_role(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_admin")

        # Create a disposable role
        role_name = f"E2E Update Target {uuid.uuid4().hex[:8]}"
        create_response = await client.post(
            "/api/v1/roles",
            json={"name": role_name, "permissions": []},
        )
        assert create_response.status_code in (200, 201)
        created_id = create_response.json().get(
            "data",
            create_response.json(),
        )["id"]

        # Update
        update_response = await client.patch(
            f"/api/v1/roles/{created_id}",
            json={"name": f"E2E Updated {uuid.uuid4().hex[:8]}"},
        )
        assert update_response.status_code == 200

        # Cleanup
        await client.delete(f"/api/v1/roles/{created_id}")

    async def test_admin_can_delete_role(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_admin")

        # Create
        role_name = f"E2E Delete Target {uuid.uuid4().hex[:8]}"
        create_response = await client.post(
            "/api/v1/roles",
            json={"name": role_name, "permissions": []},
        )
        assert create_response.status_code in (200, 201)
        created_id = create_response.json().get(
            "data",
            create_response.json(),
        )["id"]

        # Delete
        delete_response = await client.delete(f"/api/v1/roles/{created_id}")
        assert delete_response.status_code in (200, 204)

        # Verify gone
        get_response = await client.get(f"/api/v1/roles/{created_id}")
        assert get_response.status_code == 404
