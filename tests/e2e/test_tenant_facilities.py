"""E2E tests for tenant facility endpoints via real API Gateway.

Verifies /api/v1/facilities CRUD operations with RLS isolation.
"""

import uuid
from collections.abc import Callable

import httpx
import pytest

from tests.e2e.conftest import E2EWorld

pytestmark = pytest.mark.e2e


class TestListFacilities:
    """Verify tenant users can list facilities scoped to their org."""

    async def test_admin_can_list_facilities(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_admin")

        response = await client.get("/api/v1/facilities")

        assert response.status_code == 200
        body = response.json()
        data = body.get("data", body)
        facility_names = [f["name"] for f in data["items"]]
        assert e2e_test_world.org_a_facility_name in facility_names

    async def test_viewer_can_list_facilities(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_viewer")

        response = await client.get("/api/v1/facilities")

        assert response.status_code == 200

    async def test_facilities_scoped_to_own_org(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_admin")

        response = await client.get("/api/v1/facilities")

        assert response.status_code == 200
        body = response.json()
        data = body.get("data", body)
        facility_names = [f["name"] for f in data["items"]]
        assert e2e_test_world.org_b_facility_name not in facility_names


class TestGetFacility:
    """Verify tenant users can get a facility by ID."""

    async def test_admin_can_get_facility_by_id(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_admin")
        facility_id = str(e2e_test_world.org_a_facility_id)

        response = await client.get(f"/api/v1/facilities/{facility_id}")

        assert response.status_code == 200
        body = response.json()
        data = body.get("data", body)
        assert data["id"] == facility_id

    async def test_get_nonexistent_facility_returns_404(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_admin")
        fake_id = str(uuid.uuid4())

        response = await client.get(f"/api/v1/facilities/{fake_id}")

        assert response.status_code == 404

    async def test_cannot_get_other_org_facility(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        """RLS prevents accessing another org's facility."""
        client = e2e_authenticated_client("org_a_admin")
        facility_id = str(e2e_test_world.org_b_facility_id)

        response = await client.get(f"/api/v1/facilities/{facility_id}")

        assert response.status_code == 404


class TestCreateFacility:
    """Verify facility creation permissions."""

    async def test_admin_can_create_facility(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_admin")

        response = await client.post(
            "/api/v1/facilities",
            json={
                "name": f"E2E Created Facility {uuid.uuid4().hex[:8]}",
                "organization_id": str(e2e_test_world.org_a_id),
                "facility_type": "acute_care",
                "address_line_1": "123 E2E Test St",
                "city": "Testville",
                "state_province": "TX",
                "postal_code": "75001",
                "country": "US",
            },
        )

        assert response.status_code in (200, 201)

    async def test_viewer_cannot_create_facility(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_viewer")

        response = await client.post(
            "/api/v1/facilities",
            json={
                "name": "Unauthorized Facility",
                "organization_id": str(e2e_test_world.org_a_id),
                "facility_type": "acute_care",
                "address_line_1": "456 Hacker St",
                "city": "Hacktown",
                "state_province": "CA",
                "postal_code": "90001",
                "country": "US",
            },
        )

        assert response.status_code == 403


class TestUpdateFacility:
    """Verify admin can update a facility."""

    async def test_admin_can_update_facility(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_admin")
        facility_id = str(e2e_test_world.org_a_facility_id)

        # Read original name
        original = await client.get(f"/api/v1/facilities/{facility_id}")
        original_name = original.json().get("data", original.json())["name"]

        # Update
        response = await client.patch(
            f"/api/v1/facilities/{facility_id}",
            json={"name": "E2E Updated Facility"},
        )
        assert response.status_code == 200

        # Revert
        await client.patch(
            f"/api/v1/facilities/{facility_id}",
            json={"name": original_name},
        )


class TestDeactivateFacility:
    """Verify admin can deactivate a facility."""

    async def test_admin_can_deactivate_facility(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        """Create a fresh facility then deactivate it to avoid breaking test world."""
        client = e2e_authenticated_client("org_a_admin")

        # Create a disposable facility
        create_response = await client.post(
            "/api/v1/facilities",
            json={
                "name": f"E2E Deactivate Target {uuid.uuid4().hex[:8]}",
                "organization_id": str(e2e_test_world.org_a_id),
                "facility_type": "acute_care",
                "address_line_1": "789 Deactivate St",
                "city": "Testville",
                "state_province": "TX",
                "postal_code": "75001",
                "country": "US",
            },
        )
        assert create_response.status_code in (200, 201)
        created_id = create_response.json().get("data", create_response.json())["id"]

        # Deactivate
        response = await client.post(f"/api/v1/facilities/{created_id}/deactivate")

        assert response.status_code == 200
