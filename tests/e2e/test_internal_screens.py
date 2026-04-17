"""E2E tests for internal screen endpoints via real API Gateway.

Verifies GET /internal/v1/screens and GET /internal/v1/screens/{code}.
"""

from collections.abc import Callable

import httpx
import pytest

from tests.e2e.conftest import E2EWorld

pytestmark = pytest.mark.e2e


class TestListScreens:
    """Verify sysadmin can list internal screens."""

    async def test_sysadmin_can_list_screens(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("sysadmin")

        response = await client.get("/internal/v1/screens")

        assert response.status_code == 200
        body = response.json()
        data = body.get("data", body)
        assert len(data["items"]) > 0

    async def test_tenant_user_cannot_list_internal_screens(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_admin")

        response = await client.get("/internal/v1/screens")

        assert response.status_code == 403


class TestGetScreen:
    """Verify sysadmin can get an internal screen by code."""

    async def test_sysadmin_can_get_screen_by_code(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("sysadmin")

        response = await client.get("/internal/v1/screens/internal_organizations")

        assert response.status_code == 200
        body = response.json()
        data = body.get("data", body)
        assert data["code"] == "internal_organizations"

    async def test_get_nonexistent_screen_returns_404(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("sysadmin")

        response = await client.get("/internal/v1/screens/nonexistent_screen_code")

        assert response.status_code == 404
