"""E2E tests for the audit listener Lambda.

Verifies that API operations produce audit log entries via the full chain:
API call → publish_event() → EventBridge → Audit Lambda → audit_log table.
"""

import uuid
from collections.abc import Callable

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.user_management.models.audit_log import AuditLog
from tests.e2e.conftest import E2EWorld

pytestmark = pytest.mark.e2e


class TestAuditListenerRoleEvents:
    """Verify role CRUD operations produce audit log entries."""

    async def test_role_create_produces_audit_entry(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
        e2e_read_session: AsyncSession,
        poll_until: Callable,
    ) -> None:
        client = e2e_authenticated_client("org_a_admin")
        role_name = f"E2E Audit Role {uuid.uuid4().hex[:8]}"

        # Create a role via API
        response = await client.post(
            "/api/v1/roles",
            json={"name": role_name, "permissions": []},
        )
        assert response.status_code in (200, 201)
        created_id = response.json()["data"]["id"]

        # Poll audit_log for the create entry
        async def check_audit() -> AuditLog | None:
            result = await e2e_read_session.execute(
                select(AuditLog).where(
                    AuditLog.resource_id == uuid.UUID(created_id),
                    AuditLog.action == "created",
                    AuditLog.resource_type == "role",
                ),
            )
            return result.scalar_one_or_none()

        entry = await poll_until(check_audit)
        assert entry is not None, f"No audit entry for role create {created_id}"
        assert entry.action == "created"
        assert entry.resource_type == "role"

        # Cleanup
        await client.delete(f"/api/v1/roles/{created_id}")

    async def test_role_update_produces_audit_entry(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
        e2e_read_session: AsyncSession,
        poll_until: Callable,
    ) -> None:
        client = e2e_authenticated_client("org_a_admin")

        # Create a disposable role
        role_name = f"E2E Audit Update {uuid.uuid4().hex[:8]}"
        create_response = await client.post(
            "/api/v1/roles",
            json={"name": role_name, "permissions": []},
        )
        assert create_response.status_code in (200, 201)
        created_id = create_response.json()["data"]["id"]

        # Update the role
        update_response = await client.patch(
            f"/api/v1/roles/{created_id}",
            json={"name": f"E2E Audit Updated {uuid.uuid4().hex[:8]}"},
        )
        assert update_response.status_code == 200

        # Poll audit_log for the update entry
        async def check_audit() -> AuditLog | None:
            result = await e2e_read_session.execute(
                select(AuditLog).where(
                    AuditLog.resource_id == uuid.UUID(created_id),
                    AuditLog.action == "updated",
                    AuditLog.resource_type == "role",
                ),
            )
            return result.scalar_one_or_none()

        entry = await poll_until(check_audit)
        assert entry is not None, f"No audit entry for role update {created_id}"
        assert entry.action == "updated"
        assert entry.resource_type == "role"

        # Cleanup
        await client.delete(f"/api/v1/roles/{created_id}")

    async def test_role_delete_produces_audit_entry(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
        e2e_read_session: AsyncSession,
        poll_until: Callable,
    ) -> None:
        client = e2e_authenticated_client("org_a_admin")

        # Create a disposable role
        role_name = f"E2E Audit Delete {uuid.uuid4().hex[:8]}"
        create_response = await client.post(
            "/api/v1/roles",
            json={"name": role_name, "permissions": []},
        )
        assert create_response.status_code in (200, 201)
        created_id = create_response.json()["data"]["id"]

        # Delete the role
        delete_response = await client.delete(f"/api/v1/roles/{created_id}")
        assert delete_response.status_code in (200, 204)

        # Poll audit_log for the deactivated entry
        async def check_audit() -> AuditLog | None:
            result = await e2e_read_session.execute(
                select(AuditLog).where(
                    AuditLog.resource_id == uuid.UUID(created_id),
                    AuditLog.action == "deactivated",
                    AuditLog.resource_type == "role",
                ),
            )
            return result.scalar_one_or_none()

        entry = await poll_until(check_audit)
        assert entry is not None, f"No audit entry for role delete {created_id}"
        assert entry.action == "deactivated"
        assert entry.resource_type == "role"


class TestAuditListenerFacilityEvents:
    """Verify facility operations produce audit log entries."""

    async def test_facility_create_produces_audit_entry(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
        e2e_read_session: AsyncSession,
        poll_until: Callable,
    ) -> None:
        client = e2e_authenticated_client("org_a_admin")

        # Create a facility
        response = await client.post(
            "/api/v1/facilities",
            json={
                "name": f"E2E Audit Facility {uuid.uuid4().hex[:8]}",
                "organization_id": str(e2e_test_world.org_a_id),
                "facility_type": "acute_care",
                "address_line_1": "123 Audit Test St",
                "city": "Testville",
                "state_province": "TX",
                "postal_code": "75001",
                "country": "US",
            },
        )
        assert response.status_code in (200, 201)
        created_id = response.json()["data"]["id"]

        # Poll audit_log for the create entry
        async def check_audit() -> AuditLog | None:
            result = await e2e_read_session.execute(
                select(AuditLog).where(
                    AuditLog.resource_id == uuid.UUID(created_id),
                    AuditLog.action == "created",
                    AuditLog.resource_type == "facility",
                ),
            )
            return result.scalar_one_or_none()

        entry = await poll_until(check_audit)
        assert entry is not None, f"No audit entry for facility create {created_id}"
        assert entry.action == "created"
        assert entry.resource_type == "facility"

        # Cleanup
        await client.post(f"/api/v1/facilities/{created_id}/deactivate")


class TestAuditListenerOrgEvents:
    """Verify organization status changes produce audit log entries."""

    async def test_org_suspend_produces_audit_entry(
        self,
        e2e_authenticated_client: Callable[[str], httpx.AsyncClient],
        e2e_test_world: E2EWorld,
        e2e_read_session: AsyncSession,
        poll_until: Callable,
    ) -> None:
        client = e2e_authenticated_client("sysadmin")
        org_id = str(e2e_test_world.org_a_id)

        # Suspend the organization
        response = await client.patch(
            f"/internal/v1/organizations/{org_id}/status",
            json={"status": "suspended"},
        )
        assert response.status_code == 200

        # Poll audit_log for the suspended entry
        async def check_audit() -> AuditLog | None:
            result = await e2e_read_session.execute(
                select(AuditLog).where(
                    AuditLog.resource_id == uuid.UUID(org_id),
                    AuditLog.action == "suspended",
                    AuditLog.resource_type == "organization",
                ),
            )
            return result.scalar_one_or_none()

        try:
            entry = await poll_until(check_audit)
            assert entry is not None, f"No audit entry for org suspend {org_id}"
            assert entry.action == "suspended"
            assert entry.resource_type == "organization"
        finally:
            # Revert to active regardless of assertion outcome
            revert = await client.patch(
                f"/internal/v1/organizations/{org_id}/status",
                json={"status": "active"},
            )
            assert revert.status_code == 200
