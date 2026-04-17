"""E2E tests for tenant screen endpoints via real API Gateway.

Verifies GET /api/v1/screens and GET /api/v1/screens/{code}.
"""

from collections.abc import Callable

import httpx
import pytest

from tests.e2e.conftest import E2EWorld

pytestmark = pytest.mark.e2e


class TestListScreens:
    """Verify tenant users can list available screens."""

    async def test_admin_can_list_screens(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_admin")

        response = await client.get("/api/v1/screens")

        assert response.status_code == 200
        body = response.json()
        data = body.get("data", body)
        assert len(data["items"]) > 0

    async def test_viewer_can_list_screens(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_viewer")

        response = await client.get("/api/v1/screens")

        assert response.status_code == 200


class TestGetScreen:
    """Verify tenant users can get a screen by code."""

    async def test_admin_can_get_screen_by_code(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_admin")

        response = await client.get("/api/v1/screens/tenant_users")

        assert response.status_code == 200
        body = response.json()
        data = body.get("data", body)
        assert data["code"] == "tenant_users"

    async def test_get_nonexistent_screen_returns_404(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_admin")

        response = await client.get("/api/v1/screens/nonexistent_screen_code")

        assert response.status_code == 404
