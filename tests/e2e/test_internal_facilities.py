"""E2E tests for internal facility endpoints via real API Gateway.

Verifies /internal/v1/facilities CRUD operations.
"""

import uuid
from collections.abc import Callable

import httpx
import pytest

from tests.e2e.conftest import E2EWorld

pytestmark = pytest.mark.e2e


class TestListFacilities:
    """Verify sysadmin can list and filter facilities."""

    async def test_sysadmin_can_list_all_facilities(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("sysadmin")

        response = await client.get("/internal/v1/facilities")

        assert response.status_code == 200

    async def test_sysadmin_can_filter_by_org(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("sysadmin")
        org_id = str(e2e_test_world.org_a_id)

        response = await client.get(
            "/internal/v1/facilities",
            params={"organization_id": org_id},
        )

        assert response.status_code == 200
        body = response.json()
        data = body.get("data", body)
        for facility in data["items"]:
            assert facility["organization_id"] == org_id


class TestGetFacility:
    """Verify sysadmin can get a facility by ID."""

    async def test_sysadmin_can_get_facility_by_id(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("sysadmin")
        facility_id = str(e2e_test_world.org_a_facility_id)

        response = await client.get(f"/internal/v1/facilities/{facility_id}")

        assert response.status_code == 200
        body = response.json()
        data = body.get("data", body)
        assert data["id"] == facility_id

    async def test_get_nonexistent_facility_returns_404(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("sysadmin")
        fake_id = str(uuid.uuid4())

        response = await client.get(f"/internal/v1/facilities/{fake_id}")

        assert response.status_code == 404


class TestCreateFacility:
    """Verify sysadmin can create facilities."""

    async def test_sysadmin_can_create_facility(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("sysadmin")

        response = await client.post(
            "/internal/v1/facilities",
            json={
                "name": f"E2E Internal Facility {uuid.uuid4().hex[:8]}",
                "organization_id": str(e2e_test_world.org_a_id),
                "facility_type": "acute_care",
                "address_line_1": "100 Internal St",
                "city": "Adminville",
                "state_province": "NY",
                "postal_code": "10001",
                "country": "US",
            },
        )

        assert response.status_code in (200, 201)


class TestUpdateFacility:
    """Verify sysadmin can update facilities."""

    async def test_sysadmin_can_update_facility(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("sysadmin")
        facility_id = str(e2e_test_world.org_a_facility_id)

        # Read original
        original = await client.get(f"/internal/v1/facilities/{facility_id}")
        original_name = original.json().get("data", original.json())["name"]

        # Update
        response = await client.patch(
            f"/internal/v1/facilities/{facility_id}",
            json={"name": "E2E Internal Updated"},
        )
        assert response.status_code == 200

        # Revert
        await client.patch(
            f"/internal/v1/facilities/{facility_id}",
            json={"name": original_name},
        )
