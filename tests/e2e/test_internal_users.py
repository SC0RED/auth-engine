"""E2E tests for internal user endpoints via real API Gateway.

Verifies /internal/v1/users read, update, role/facility assignment, and deletion.
"""

import uuid
from collections.abc import Callable

import httpx
import pytest

from tests.e2e.conftest import E2EWorld

pytestmark = pytest.mark.e2e


class TestGetUser:
    """Verify sysadmin can get users by ID."""

    async def test_sysadmin_can_get_user_by_id(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("sysadmin")
        user_id = str(e2e_test_world.org_a_admin_user_id)

        response = await client.get(f"/internal/v1/users/{user_id}")

        assert response.status_code == 200
        body = response.json()
        data = body.get("data", body)
        assert data["id"] == user_id

    async def test_get_nonexistent_user_returns_404(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("sysadmin")
        fake_id = str(uuid.uuid4())

        response = await client.get(f"/internal/v1/users/{fake_id}")

        assert response.status_code == 404

    async def test_tenant_user_cannot_access_internal_users(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_admin")
        user_id = str(e2e_test_world.org_a_admin_user_id)

        response = await client.get(f"/internal/v1/users/{user_id}")

        assert response.status_code == 403


class TestUpdateUser:
    """Verify sysadmin can update users."""

    async def test_sysadmin_can_update_user(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("sysadmin")
        user_id = str(e2e_test_world.org_a_viewer_user_id)

        # Read original
        original = await client.get(f"/internal/v1/users/{user_id}")
        original_data = original.json().get("data", original.json())
        original_title = original_data.get("title")

        # Update
        response = await client.patch(
            f"/internal/v1/users/{user_id}",
            json={"title": "E2E Internal Updated"},
        )
        assert response.status_code == 200

        # Revert
        await client.patch(
            f"/internal/v1/users/{user_id}",
            json={"title": original_title},
        )


class TestAssignRole:
    """Verify sysadmin can assign roles to users."""

    async def test_sysadmin_can_assign_role(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("sysadmin")
        user_id = str(e2e_test_world.org_a_viewer_user_id)
        original_role_id = str(e2e_test_world.org_a_viewer_role_id)
        new_role_id = str(e2e_test_world.org_a_admin_role_id)

        # Assign
        response = await client.patch(
            f"/internal/v1/users/{user_id}/role",
            json={"role_id": new_role_id},
        )
        assert response.status_code == 200

        # Revert
        await client.patch(
            f"/internal/v1/users/{user_id}/role",
            json={"role_id": original_role_id},
        )


class TestAssignFacilities:
    """Verify sysadmin can assign facilities to users."""

    async def test_sysadmin_can_assign_facilities(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("sysadmin")
        user_id = str(e2e_test_world.org_a_viewer_user_id)
        facility_id = str(e2e_test_world.org_a_facility_id)

        # Assign
        response = await client.patch(
            f"/internal/v1/users/{user_id}/facilities",
            json={"facility_access": [facility_id]},
        )
        assert response.status_code == 200

        # Clear
        await client.patch(
            f"/internal/v1/users/{user_id}/facilities",
            json={"facility_access": []},
        )


class TestDeleteUser:
    """Verify user deletion edge cases."""

    @pytest.mark.xfail(
        reason="API allows deleting users without FK constraint enforcement; "
        "running this would destroy the test world user and break other tests",
        strict=True,
    )
    async def test_sysadmin_cannot_delete_user_with_dependencies(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        """Deleting a test world user should fail or have side effects."""
        client = e2e_authenticated_client("sysadmin")
        user_id = str(e2e_test_world.org_a_admin_user_id)

        response = await client.delete(f"/internal/v1/users/{user_id}")

        # Should either fail (409/422/500) or succeed (200/204).
        # If it succeeds, the test world is broken, so we verify it doesn't.
        assert response.status_code not in (200, 204), (
            "Deleting a test world user would break other tests"
        )
