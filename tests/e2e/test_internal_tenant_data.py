"""E2E tests for internal tenant data access endpoints via real API Gateway.

Exercises consent-gated, read-only access to a specific tenant's data:
- Consent gate (allow_platform_admin_access)
- Auth gate (internal-only access)
- Data retrieval (org, users, roles, facilities, audit logs)
- Cross-tenant isolation via RLS
- Pagination
"""

import uuid
from collections.abc import Callable

import httpx
import pytest

from tests.e2e.conftest import E2EWorld

pytestmark = pytest.mark.e2e

# Org A has allow_platform_admin_access=True (set in conftest)
# Org B has allow_platform_admin_access=False (factory default)


# ---------------------------------------------------------------------------
# Consent gate
# ---------------------------------------------------------------------------


class TestConsentGate:
    """Verify consent flag controls access to tenant data endpoints."""

    async def test_sysadmin_can_view_consented_org(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("sysadmin")
        org_id = str(e2e_test_world.org_a_id)

        response = await client.get(f"/internal/v1/tenant/{org_id}")

        assert response.status_code == 200
        body = response.json()
        assert body["data"]["id"] == org_id

    async def test_sysadmin_blocked_from_non_consented_org(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("sysadmin")
        org_id = str(e2e_test_world.org_b_id)

        response = await client.get(f"/internal/v1/tenant/{org_id}")

        assert response.status_code == 403

    async def test_sysadmin_blocked_from_non_consented_org_users(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("sysadmin")
        org_id = str(e2e_test_world.org_b_id)

        response = await client.get(f"/internal/v1/tenant/{org_id}/users")

        assert response.status_code == 403


# ---------------------------------------------------------------------------
# Auth gate
# ---------------------------------------------------------------------------


class TestAuthGate:
    """Verify only internal users can access tenant data endpoints."""

    async def test_tenant_user_cannot_access_tenant_data(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_admin")
        org_id = str(e2e_test_world.org_a_id)

        response = await client.get(f"/internal/v1/tenant/{org_id}")

        assert response.status_code == 403

    async def test_unauthenticated_cannot_access_tenant_data(
        self,
        e2e_client: httpx.AsyncClient,
        e2e_test_world: E2EWorld,
    ):
        org_id = str(e2e_test_world.org_a_id)

        response = await e2e_client.get(f"/internal/v1/tenant/{org_id}")

        assert response.status_code == 401

    async def test_nonexistent_org_returns_404(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("sysadmin")
        fake_id = str(uuid.uuid4())

        response = await client.get(f"/internal/v1/tenant/{fake_id}")

        assert response.status_code == 404


# ---------------------------------------------------------------------------
# Data access (consented org A)
# ---------------------------------------------------------------------------


class TestTenantDataAccess:
    """Verify sysadmin can read data from a consented organization."""

    async def test_sysadmin_can_list_tenant_users(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("sysadmin")
        org_id = str(e2e_test_world.org_a_id)

        response = await client.get(f"/internal/v1/tenant/{org_id}/users")

        assert response.status_code == 200
        body = response.json()
        data = body["data"]
        assert "items" in data
        assert "pagination" in data
        assert data["pagination"]["total_count"] >= 2  # org_a_admin + org_a_viewer

    async def test_sysadmin_can_get_tenant_user(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("sysadmin")
        org_id = str(e2e_test_world.org_a_id)
        user_id = str(e2e_test_world.org_a_admin_user_id)

        response = await client.get(f"/internal/v1/tenant/{org_id}/users/{user_id}")

        assert response.status_code == 200
        body = response.json()
        assert body["data"]["id"] == user_id

    async def test_sysadmin_can_list_tenant_roles(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("sysadmin")
        org_id = str(e2e_test_world.org_a_id)

        response = await client.get(f"/internal/v1/tenant/{org_id}/roles")

        assert response.status_code == 200
        body = response.json()
        data = body["data"]
        assert "items" in data
        assert data["pagination"]["total_count"] >= 2  # admin + viewer roles
        role_names = [item["name"] for item in data["items"]]
        assert e2e_test_world.org_a_admin_role_name in role_names

    async def test_sysadmin_can_get_tenant_role(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("sysadmin")
        org_id = str(e2e_test_world.org_a_id)
        role_id = str(e2e_test_world.org_a_admin_role_id)

        response = await client.get(f"/internal/v1/tenant/{org_id}/roles/{role_id}")

        assert response.status_code == 200
        body = response.json()
        assert body["data"]["id"] == role_id

    async def test_sysadmin_can_list_tenant_facilities(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("sysadmin")
        org_id = str(e2e_test_world.org_a_id)

        response = await client.get(f"/internal/v1/tenant/{org_id}/facilities")

        assert response.status_code == 200
        body = response.json()
        data = body["data"]
        assert "items" in data
        assert "pagination" in data
        assert data["pagination"]["total_count"] >= 0

    async def test_sysadmin_can_list_tenant_audit_logs(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("sysadmin")
        org_id = str(e2e_test_world.org_a_id)

        response = await client.get(f"/internal/v1/tenant/{org_id}/audit-logs")

        assert response.status_code == 200
        body = response.json()
        data = body["data"]
        assert "items" in data
        assert "pagination" in data
        assert data["pagination"]["total_count"] >= 0


# ---------------------------------------------------------------------------
# Cross-tenant isolation
# ---------------------------------------------------------------------------


class TestCrossTenantIsolation:
    """Verify RLS prevents leaking data across tenant boundaries."""

    async def test_tenant_data_does_not_leak_other_org_users(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        """Listing org_a users must not include org_b users."""
        client = e2e_authenticated_client("sysadmin")
        org_id = str(e2e_test_world.org_a_id)

        response = await client.get(f"/internal/v1/tenant/{org_id}/users?page_size=100")

        assert response.status_code == 200
        user_ids = [item["id"] for item in response.json()["data"]["items"]]
        assert str(e2e_test_world.org_b_admin_user_id) not in user_ids
        assert str(e2e_test_world.org_b_viewer_user_id) not in user_ids

    async def test_get_user_from_wrong_org_returns_404(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        """Fetching an org_b user under org_a's URL should 404 (RLS + org_id filter)."""
        client = e2e_authenticated_client("sysadmin")
        org_id = str(e2e_test_world.org_a_id)
        wrong_user_id = str(e2e_test_world.org_b_admin_user_id)

        response = await client.get(f"/internal/v1/tenant/{org_id}/users/{wrong_user_id}")

        assert response.status_code == 404

    async def test_tenant_roles_do_not_leak_across_orgs(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        """Listing org_a roles must not include org_b roles."""
        client = e2e_authenticated_client("sysadmin")
        org_id = str(e2e_test_world.org_a_id)

        response = await client.get(f"/internal/v1/tenant/{org_id}/roles?page_size=100")

        assert response.status_code == 200
        role_names = [item["name"] for item in response.json()["data"]["items"]]
        assert e2e_test_world.org_b_admin_role_name not in role_names
        assert e2e_test_world.org_b_viewer_role_name not in role_names


# ---------------------------------------------------------------------------
# Pagination
# ---------------------------------------------------------------------------


class TestPagination:
    """Verify pagination parameters are respected."""

    async def test_list_users_pagination_params(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("sysadmin")
        org_id = str(e2e_test_world.org_a_id)

        response = await client.get(f"/internal/v1/tenant/{org_id}/users?page=1&page_size=1")

        assert response.status_code == 200
        data = response.json()["data"]
        assert data["pagination"]["page"] == 1
        assert data["pagination"]["page_size"] == 1
        assert len(data["items"]) <= 1
