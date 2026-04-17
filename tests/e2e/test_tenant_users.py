"""E2E tests for tenant user endpoints via real API Gateway.

Verifies /api/v1/users read, update, role assignment, facility assignment,
and deactivation.
"""

import uuid
from collections.abc import Callable

import httpx
import pytest

from tests.e2e.conftest import E2EWorld

pytestmark = pytest.mark.e2e


class TestGetUser:
    """Verify tenant users can get user by ID with RLS isolation."""

    async def test_admin_can_get_user_by_id(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_admin")
        user_id = str(e2e_test_world.org_a_admin_user_id)

        response = await client.get(f"/api/v1/users/{user_id}")

        assert response.status_code == 200
        body = response.json()
        data = body.get("data", body)
        assert data["id"] == user_id

    async def test_get_nonexistent_user_returns_404(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_admin")
        fake_id = str(uuid.uuid4())

        response = await client.get(f"/api/v1/users/{fake_id}")

        assert response.status_code == 404

    async def test_cannot_get_other_org_user(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        """RLS prevents accessing another org's users."""
        client = e2e_authenticated_client("org_a_admin")
        user_id = str(e2e_test_world.org_b_admin_user_id)

        response = await client.get(f"/api/v1/users/{user_id}")

        assert response.status_code == 404


class TestUpdateProfile:
    """Verify users can update their own profile."""

    async def test_admin_can_update_own_profile(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_admin")

        # Read original
        original = await client.get("/api/v1/users/me")
        original_data = original.json().get("data", original.json())
        original_title = original_data.get("title")

        # Update
        response = await client.patch(
            "/api/v1/users/me",
            json={"title": "E2E Updated Title"},
        )
        assert response.status_code == 200

        # Revert
        await client.patch(
            "/api/v1/users/me",
            json={"title": original_title},
        )

    async def test_viewer_can_update_own_profile(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_viewer")

        # Read original
        original = await client.get("/api/v1/users/me")
        original_data = original.json().get("data", original.json())
        original_title = original_data.get("title")

        # Update
        response = await client.patch(
            "/api/v1/users/me",
            json={"title": "E2E Viewer Title"},
        )
        assert response.status_code == 200

        # Revert
        await client.patch(
            "/api/v1/users/me",
            json={"title": original_title},
        )


class TestUpdateUser:
    """Verify admin can update other users and viewer cannot."""

    async def test_admin_can_update_user(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_admin")
        user_id = str(e2e_test_world.org_a_viewer_user_id)

        # Read original
        original = await client.get(f"/api/v1/users/{user_id}")
        original_data = original.json().get("data", original.json())
        original_title = original_data.get("title")

        # Update
        response = await client.patch(
            f"/api/v1/users/{user_id}",
            json={"title": "E2E Admin Updated"},
        )
        assert response.status_code == 200

        # Revert
        await client.patch(
            f"/api/v1/users/{user_id}",
            json={"title": original_title},
        )

    async def test_viewer_cannot_update_other_user(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_viewer")
        user_id = str(e2e_test_world.org_a_admin_user_id)

        response = await client.patch(
            f"/api/v1/users/{user_id}",
            json={"title": "Hacked Title"},
        )

        assert response.status_code == 403


class TestAssignRole:
    """Verify admin can assign roles to users."""

    async def test_admin_can_assign_role(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_admin")
        user_id = str(e2e_test_world.org_a_viewer_user_id)
        original_role_id = str(e2e_test_world.org_a_viewer_role_id)
        new_role_id = str(e2e_test_world.org_a_admin_role_id)

        # Assign admin role
        response = await client.patch(
            f"/api/v1/users/{user_id}/role",
            json={"role_id": new_role_id},
        )
        assert response.status_code == 200

        # Revert to original role
        await client.patch(
            f"/api/v1/users/{user_id}/role",
            json={"role_id": original_role_id},
        )

    async def test_viewer_cannot_assign_role(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_viewer")
        user_id = str(e2e_test_world.org_a_admin_user_id)

        response = await client.patch(
            f"/api/v1/users/{user_id}/role",
            json={"role_id": str(e2e_test_world.org_a_viewer_role_id)},
        )

        assert response.status_code == 403


class TestAssignFacilities:
    """Verify admin can assign facilities to users."""

    async def test_admin_can_assign_facilities(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_admin")
        user_id = str(e2e_test_world.org_a_viewer_user_id)
        facility_id = str(e2e_test_world.org_a_facility_id)

        # Assign facility
        response = await client.patch(
            f"/api/v1/users/{user_id}/facilities",
            json={"facility_access": [facility_id]},
        )
        assert response.status_code == 200

        # Clear facility assignment
        await client.patch(
            f"/api/v1/users/{user_id}/facilities",
            json={"facility_access": []},
        )

    async def test_viewer_cannot_assign_facilities(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_viewer")
        user_id = str(e2e_test_world.org_a_admin_user_id)

        response = await client.patch(
            f"/api/v1/users/{user_id}/facilities",
            json={"facility_access": [str(e2e_test_world.org_a_facility_id)]},
        )

        assert response.status_code == 403


class TestDeactivateUser:
    """Verify admin can deactivate a user via tenant API."""

    async def test_admin_can_deactivate_user(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ) -> None:
        """Create a disposable user then deactivate via DELETE /api/v1/users/{id}."""
        client = e2e_authenticated_client("sysadmin")
        run_id = uuid.uuid4().hex[:8]
        email = f"e2e-deactivate-{run_id}@development.app.io"

        # Create user via internal API (client is sysadmin)
        create_response = await client.post(
            "/internal/v1/users",
            params={"organization_id": str(e2e_test_world.org_a_id)},
            json={
                "email": email,
                "username": f"e2e-deactivate-{run_id}",
                "name": f"E2E Deactivate Target {run_id}",
                "role_id": str(e2e_test_world.org_a_viewer_role_id),
                "password": "E2eTest!Deactivate99",
                "force_password_change": False,
            },
        )
        assert create_response.status_code in (200, 201)
        user_id = create_response.json()["data"]["id"]

        # Switch to tenant client and deactivate
        client = e2e_authenticated_client("org_a_admin")
        response = await client.delete(f"/api/v1/users/{user_id}")

        assert response.status_code == 200
        data = response.json()["data"]
        assert data["status"] == "deactivated"
