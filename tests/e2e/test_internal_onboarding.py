"""E2E tests for internal onboarding endpoint via real API Gateway.

Verifies POST /internal/v1/onboarding. Creates real Cognito users,
so cleanup is critical.
"""

import contextlib
import uuid
from collections.abc import Callable

import httpx
import pytest

from tests.e2e.conftest import E2EWorld

pytestmark = pytest.mark.e2e


class TestOnboarding:
    """Verify the onboarding endpoint creates a complete tenant."""

    @pytest.mark.xfail(
        reason="Ltree type bug: 'str' object has no attribute 'path' on org creation",
        strict=False,
    )
    async def test_sysadmin_can_onboard_tenant(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
        cognito_client,
        e2e_cognito_user_pool_id: str,
    ):
        client = e2e_authenticated_client("sysadmin")
        run_id = uuid.uuid4().hex[:8]
        admin_email = f"e2e-onboard-{run_id}@development.app.io"

        response = await client.post(
            "/internal/v1/onboarding",
            json={
                "organization_name": f"E2E Onboard Org {run_id}",
                "organization_type_id": str(e2e_test_world.org_type_id),
                "tenant_type": "standard",
                "subscription_tier": "basic",
                "facility_name": f"E2E Onboard Facility {run_id}",
                "facility_type": "acute_care",
                "address_line_1": "1 Onboard St",
                "city": "Onboardville",
                "state_province": "TX",
                "postal_code": "75001",
                "country": "US",
                "admin_email": admin_email,
                "admin_name": f"E2E Admin {run_id}",
                "admin_username": admin_email,
            },
        )

        assert response.status_code in (200, 201)
        body = response.json()
        data = body.get("data", body)
        assert "organization_id" in data
        assert "facility_id" in data
        assert "admin_user_id" in data

        # Cleanup: delete the Cognito user created by onboarding
        with contextlib.suppress(Exception):
            cognito_client.admin_delete_user(
                UserPoolId=e2e_cognito_user_pool_id,
                Username=admin_email,
            )

    async def test_tenant_user_cannot_onboard(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("org_a_admin")

        response = await client.post(
            "/internal/v1/onboarding",
            json={
                "organization_name": "Unauthorized Onboard",
                "organization_type_id": str(e2e_test_world.org_type_id),
                "tenant_type": "standard",
                "subscription_tier": "basic",
                "facility_name": "Unauthorized Facility",
                "facility_type": "acute_care",
                "address_line_1": "1 Hacker St",
                "city": "Hacktown",
                "state_province": "CA",
                "postal_code": "90001",
                "country": "US",
                "admin_email": "hacker@test.com",
                "admin_name": "Hacker",
                "admin_username": "hacker@test.com",
            },
        )

        assert response.status_code == 403

    async def test_onboarding_with_invalid_data_returns_422(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
    ):
        client = e2e_authenticated_client("sysadmin")

        response = await client.post(
            "/internal/v1/onboarding",
            json={"organization_name": "Missing Fields"},
        )

        assert response.status_code == 422
