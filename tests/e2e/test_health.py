"""E2E tests for public and health endpoints via real API Gateway.

Tests verify unauthenticated and authenticated endpoints return expected responses.
"""

from collections.abc import Callable

import httpx
import pytest

from tests.e2e.conftest import E2EWorld

pytestmark = pytest.mark.e2e


class TestPublicEndpoints:
    """Test endpoints accessible without authentication."""

    async def test_health_returns_status(self, e2e_client: httpx.AsyncClient):
        response = await e2e_client.get("/health")

        assert response.status_code == 200
        body = response.json()
        assert "status" in body


class TestAuthenticatedRootEndpoint:
    """Test root endpoint that requires Cognito auth."""

    async def test_root_returns_ok(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("sysadmin")

        response = await client.get("/")

        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "ok"
