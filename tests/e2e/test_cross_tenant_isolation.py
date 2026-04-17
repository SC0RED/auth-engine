"""E2E tests for cross-tenant isolation, route boundaries, and permissions.

Exercises the full production auth chain via real API Gateway:
- Route isolation (tenant vs internal)
- Cross-org data isolation via RLS
- Viewer permission enforcement
- Unauthenticated request rejection
"""

from collections.abc import Callable

import httpx
import pytest

from tests.e2e.conftest import E2EWorld

pytestmark = pytest.mark.e2e


# ---------------------------------------------------------------------------
# Route isolation: tenant user <-> internal endpoints
# ---------------------------------------------------------------------------


class TestRouteIsolation:
    """Verify route type boundaries are enforced."""

    async def test_tenant_user_cannot_access_internal_organizations(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_admin")

        response = await client.get("/internal/v1/organizations")

        assert response.status_code == 403

    async def test_tenant_user_cannot_access_internal_users(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_admin")

        response = await client.get("/internal/v1/users")

        assert response.status_code == 403

    async def test_internal_user_cannot_access_tenant_organizations(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("sysadmin")

        response = await client.get("/api/v1/organizations/me")

        assert response.status_code == 403

    async def test_internal_user_cannot_access_tenant_users(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("sysadmin")

        response = await client.get("/api/v1/users")

        assert response.status_code == 403


# ---------------------------------------------------------------------------
# Cross-org isolation: roles endpoint
# ---------------------------------------------------------------------------


class TestCrossOrgRoleIsolation:
    """Verify that each org can only see its own roles."""

    async def test_org_a_admin_can_list_own_roles(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_admin")

        response = await client.get("/api/v1/roles")

        assert response.status_code == 200
        body = response.json()
        items = body["data"]["items"]
        role_names = [r["name"] for r in items]
        assert e2e_test_world.org_a_admin_role_name in role_names

    async def test_org_b_admin_can_list_own_roles(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_b_admin")

        response = await client.get("/api/v1/roles")

        assert response.status_code == 200
        body = response.json()
        items = body["data"]["items"]
        role_names = [r["name"] for r in items]
        assert e2e_test_world.org_b_admin_role_name in role_names

    async def test_org_a_cannot_see_org_b_roles(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_admin")

        response = await client.get("/api/v1/roles")

        assert response.status_code == 200
        body = response.json()
        items = body["data"]["items"]
        role_names = [r["name"] for r in items]
        assert e2e_test_world.org_b_admin_role_name not in role_names
        assert e2e_test_world.org_b_viewer_role_name not in role_names

    async def test_org_a_cannot_get_org_b_role_by_id(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_admin")
        role_id = str(e2e_test_world.org_b_admin_role_id)

        response = await client.get(f"/api/v1/roles/{role_id}")

        assert response.status_code == 404

    async def test_org_a_cannot_update_org_b_role(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_admin")
        role_id = str(e2e_test_world.org_b_admin_role_id)

        response = await client.patch(
            f"/api/v1/roles/{role_id}",
            json={"name": "Hacked Role"},
        )

        assert response.status_code == 404

    async def test_org_a_cannot_delete_org_b_role(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_admin")
        role_id = str(e2e_test_world.org_b_admin_role_id)

        response = await client.delete(f"/api/v1/roles/{role_id}")

        assert response.status_code == 404


# ---------------------------------------------------------------------------
# Viewer permission enforcement
# ---------------------------------------------------------------------------


class TestViewerPermissionEnforcement:
    """Verify that viewers have read-only access."""

    async def test_viewer_can_list_roles(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_viewer")

        response = await client.get("/api/v1/roles")

        assert response.status_code == 200

    async def test_viewer_cannot_create_role(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_viewer")

        response = await client.post(
            "/api/v1/roles",
            json={
                "name": "Unauthorized Role",
                "description": "Should not be created",
                "permissions": [],
            },
        )

        assert response.status_code == 403

    async def test_viewer_cannot_delete_role(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_viewer")
        role_id = str(e2e_test_world.org_a_admin_role_id)

        response = await client.delete(f"/api/v1/roles/{role_id}")

        assert response.status_code == 403


# ---------------------------------------------------------------------------
# Unauthenticated access
# ---------------------------------------------------------------------------


class TestUnauthenticatedAccess:
    """Verify that API Gateway rejects requests without a valid token."""

    async def test_unauthenticated_request_returns_401(
        self,
        e2e_client: httpx.AsyncClient,
    ):
        response = await e2e_client.get("/api/v1/users")

        assert response.status_code == 401
