"""Tests for internal tenant data access router endpoints.

The consent dependency (_verify_consent_and_scope_session) is now a FastAPI
dependency that gates all endpoints. Tests patch OrganizationService and
set_tenant_context at the module level, which the dependency calls internally.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from src.auth.dependencies import get_current_user
from src.auth.models import UserClaims
from src.core.database.session import get_session
from src.exceptions import NotFoundError, AppError
from src.user_management.api.internal.tenant_data import router


def _mock_internal_user_claims() -> UserClaims:
    return UserClaims(
        sub="internal-sub",
        email="internal@app.io",
        cognito_username="internaluser",
        user_id=uuid4(),
        is_internal=True,
    )


def _mock_tenant_user_claims() -> UserClaims:
    return UserClaims(
        sub="tenant-sub",
        email="tenant@example.com",
        cognito_username="tenantuser",
        user_id=uuid4(),
        organization_id=uuid4(),
        is_internal=False,
    )


def _mock_organization(*, allow_access: bool = True) -> MagicMock:
    org = MagicMock()
    org.id = uuid4()
    org.name = "Test Org"
    org.organization_type_id = uuid4()
    org.tenant_type = "SINGLE_FACILITY"
    org.parent_id = None
    org.path = "test_org_abc12345"
    org.depth = 0
    org.status = "active"
    org.is_active = True
    org.allow_platform_admin_access = allow_access
    org.can_manage_child_roles = None
    org.can_manage_child_users = None
    org.can_view_child_dashboard = None
    org.can_receive_child_alerts = None
    org.settings = None
    org.subscription_tier = "STARTER"
    org.contract_start = None
    org.contract_end = None
    org.billing_contact_email = None
    org.primary_contact_email = "admin@test.com"
    org.onboarded_by = None
    org.onboarded_at = None
    org.created_at = datetime.now(UTC)
    org.updated_at = datetime.now(UTC)
    return org


def _mock_user() -> MagicMock:
    user = MagicMock()
    user.id = uuid4()
    user.email = "user@test.com"
    user.username = "testuser"
    user.name = "Test User"
    user.title = "Engineer"
    user.organization_id = uuid4()
    user.role_id = uuid4()
    user.facility_access = None
    user.has_all_facility_access = False
    user.status = "active"
    user.is_active = True
    user.is_internal = False
    user.authentication_provider = "cognito"
    user.last_login_at = None
    user.created_at = datetime.now(UTC)
    user.updated_at = datetime.now(UTC)
    return user


def _mock_role() -> MagicMock:
    role = MagicMock()
    role.id = uuid4()
    role.name = "Test Role"
    role.description = "A test role"
    role.organization_id = uuid4()
    role.is_system_role = False
    role.is_internal = False
    role.status = "active"
    role.is_active = True
    role.permissions = []
    role.created_at = datetime.now(UTC)
    role.updated_at = datetime.now(UTC)
    return role


def _mock_facility() -> MagicMock:
    facility = MagicMock()
    facility.id = uuid4()
    facility.name = "Test Facility"
    facility.organization_id = uuid4()
    facility.facility_type = "hospital"
    facility.address_line_1 = "123 Main St"
    facility.address_line_2 = None
    facility.city = "Atlanta"
    facility.county = "Fulton"
    facility.state_province = "GA"
    facility.postal_code = "30301"
    facility.country = "US"
    facility.latitude = Decimal("33.749")
    facility.longitude = Decimal("-84.388")
    facility.is_geocoded = True
    facility.timezone = "America/New_York"
    facility.status = "active"
    facility.is_active = True
    facility.attributes = None
    facility.created_at = datetime.now(UTC)
    facility.updated_at = datetime.now(UTC)
    return facility


def _mock_audit_log(organization_id: UUID | None = None) -> MagicMock:
    log = MagicMock()
    log.id = uuid4()
    log.timestamp = datetime.now(UTC)
    log.actor_type = "USER"
    log.actor_id = uuid4()
    log.actor_label = "admin@test.com"
    log.organization_id = organization_id
    log.action = "CREATE"
    log.resource_type = "user"
    log.resource_id = uuid4()
    log.changes = {"name": {"old": None, "new": "Test User"}}
    log.ip_address = "192.168.1.1"
    log.user_agent = "Mozilla/5.0"
    log.request_id = uuid4()
    return log


@pytest.fixture
def create_app() -> FastAPI:
    test_app = FastAPI()
    mock_session = AsyncMock()

    async def _mock_session() -> AsyncGenerator[AsyncMock, None]:
        yield mock_session

    test_app.dependency_overrides[get_session] = _mock_session
    test_app.dependency_overrides[get_current_user] = _mock_internal_user_claims
    test_app.include_router(router)

    @test_app.exception_handler(AppError)
    async def _handle_app_error(request: Request, error: AppError) -> JSONResponse:
        return JSONResponse(status_code=error.http_status, content=error.to_dict())

    return test_app


@pytest.fixture
def create_client(create_app: FastAPI) -> TestClient:
    return TestClient(create_app)


# ---------------------------------------------------------------------------
# Consent check tests (apply to all endpoints via consent dependency)
# ---------------------------------------------------------------------------


class TestConsentCheck:
    """Tests for consent verification across all endpoints."""

    def test_get_org_consent_denied_returns_403(self, create_client) -> None:
        org = _mock_organization(allow_access=False)
        with patch("src.user_management.api.internal.tenant_data.OrganizationService") as mock_cls:
            mock_cls.return_value.get_organization = AsyncMock(return_value=org)
            response = create_client.get(f"/tenant/{uuid4()}")

        assert response.status_code == 403

    def test_list_users_consent_denied_returns_403(self, create_client) -> None:
        org = _mock_organization(allow_access=False)
        with patch("src.user_management.api.internal.tenant_data.OrganizationService") as mock_cls:
            mock_cls.return_value.get_organization = AsyncMock(return_value=org)
            response = create_client.get(f"/tenant/{uuid4()}/users")

        assert response.status_code == 403

    def test_list_facilities_consent_denied_returns_403(self, create_client) -> None:
        org = _mock_organization(allow_access=False)
        with patch("src.user_management.api.internal.tenant_data.OrganizationService") as mock_cls:
            mock_cls.return_value.get_organization = AsyncMock(return_value=org)
            response = create_client.get(f"/tenant/{uuid4()}/facilities")

        assert response.status_code == 403

    def test_list_audit_logs_bypasses_consent_gate(self, create_app) -> None:
        org = _mock_organization(allow_access=False)
        mock_session = AsyncMock()

        # Mock count query result (total = 0)
        count_result = MagicMock()
        count_result.scalar_one.return_value = 0
        # Mock paginated query result (empty list)
        list_result = MagicMock()
        list_result.scalars.return_value.all.return_value = []

        mock_session.execute = AsyncMock(side_effect=[count_result, list_result])

        async def _mock_session_override():
            yield mock_session

        create_app.dependency_overrides[get_session] = _mock_session_override
        client = TestClient(create_app)

        with (
            patch("src.user_management.api.internal.tenant_data.OrganizationService") as mock_cls,
            patch(
                "src.user_management.api.internal.tenant_data.set_tenant_context",
                new_callable=AsyncMock,
            ),
        ):
            mock_cls.return_value.get_organization = AsyncMock(return_value=org)
            response = client.get(f"/tenant/{uuid4()}/audit-logs")

        assert response.status_code == 200


# ---------------------------------------------------------------------------
# Auth check tests (non-internal user)
# ---------------------------------------------------------------------------


class TestNonInternalAccess:
    """Tests for non-internal user access denial."""

    def test_get_org_non_internal_returns_403(self, create_app) -> None:
        create_app.dependency_overrides[get_current_user] = _mock_tenant_user_claims
        client = TestClient(create_app)

        response = client.get(f"/tenant/{uuid4()}")

        assert response.status_code == 403

    def test_list_users_non_internal_returns_403(self, create_app) -> None:
        create_app.dependency_overrides[get_current_user] = _mock_tenant_user_claims
        client = TestClient(create_app)

        response = client.get(f"/tenant/{uuid4()}/users")

        assert response.status_code == 403

    def test_get_role_non_internal_returns_403(self, create_app) -> None:
        create_app.dependency_overrides[get_current_user] = _mock_tenant_user_claims
        client = TestClient(create_app)

        response = client.get(f"/tenant/{uuid4()}/roles/{uuid4()}")

        assert response.status_code == 403


# ---------------------------------------------------------------------------
# Not found tests
# ---------------------------------------------------------------------------


class TestNotFound:
    """Tests for 404 when resources are not found."""

    def test_get_org_not_found_returns_404(self, create_client) -> None:
        with patch("src.user_management.api.internal.tenant_data.OrganizationService") as mock_cls:
            mock_cls.return_value.get_organization = AsyncMock(
                side_effect=NotFoundError("Organization not found")
            )
            response = create_client.get(f"/tenant/{uuid4()}")

        assert response.status_code == 404

    def test_get_user_not_found_returns_404(self, create_client) -> None:
        org = _mock_organization()
        with (
            patch(
                "src.user_management.api.internal.tenant_data.OrganizationService"
            ) as mock_org_cls,
            patch(
                "src.user_management.api.internal.tenant_data.set_tenant_context",
                new_callable=AsyncMock,
            ),
            patch("src.user_management.api.internal.tenant_data.UserService") as mock_user_cls,
        ):
            mock_org_cls.return_value.get_organization = AsyncMock(return_value=org)
            mock_user_cls.return_value.get_user = AsyncMock(
                side_effect=NotFoundError("User not found")
            )
            response = create_client.get(f"/tenant/{org.id}/users/{uuid4()}")

        assert response.status_code == 404

    def test_get_role_not_found_returns_404(self, create_client) -> None:
        org = _mock_organization()
        with (
            patch(
                "src.user_management.api.internal.tenant_data.OrganizationService"
            ) as mock_org_cls,
            patch(
                "src.user_management.api.internal.tenant_data.set_tenant_context",
                new_callable=AsyncMock,
            ),
            patch("src.user_management.api.internal.tenant_data.RoleService") as mock_role_cls,
        ):
            mock_org_cls.return_value.get_organization = AsyncMock(return_value=org)
            mock_role_cls.return_value.get_role = AsyncMock(
                side_effect=NotFoundError("Role not found")
            )
            response = create_client.get(f"/tenant/{org.id}/roles/{uuid4()}")

        assert response.status_code == 404

    def test_get_facility_not_found_returns_404(self, create_client) -> None:
        org = _mock_organization()
        with (
            patch(
                "src.user_management.api.internal.tenant_data.OrganizationService"
            ) as mock_org_cls,
            patch(
                "src.user_management.api.internal.tenant_data.set_tenant_context",
                new_callable=AsyncMock,
            ),
            patch(
                "src.user_management.api.internal.tenant_data.FacilityService"
            ) as mock_facility_cls,
        ):
            mock_org_cls.return_value.get_organization = AsyncMock(return_value=org)
            mock_facility_cls.return_value.get_facility = AsyncMock(
                side_effect=NotFoundError("Facility not found")
            )
            response = create_client.get(f"/tenant/{org.id}/facilities/{uuid4()}")

        assert response.status_code == 404


# ---------------------------------------------------------------------------
# Success tests for each endpoint
# ---------------------------------------------------------------------------


class TestGetTenantOrganization:
    """Tests for GET /tenant/{organization_id}."""

    def test_success_returns_200(self, create_client) -> None:
        org = _mock_organization()
        with (
            patch("src.user_management.api.internal.tenant_data.OrganizationService") as mock_cls,
            patch(
                "src.user_management.api.internal.tenant_data.set_tenant_context",
                new_callable=AsyncMock,
            ),
        ):
            mock_cls.return_value.get_organization = AsyncMock(return_value=org)
            response = create_client.get(f"/tenant/{org.id}")

        assert response.status_code == 200
        body = response.json()["data"]
        assert body["id"] == str(org.id)
        assert body["name"] == org.name


class TestListTenantUsers:
    """Tests for GET /tenant/{organization_id}/users."""

    def test_success_returns_paginated(self, create_client) -> None:
        org = _mock_organization()
        with (
            patch(
                "src.user_management.api.internal.tenant_data.OrganizationService"
            ) as mock_org_cls,
            patch(
                "src.user_management.api.internal.tenant_data.set_tenant_context",
                new_callable=AsyncMock,
            ),
            patch("src.user_management.api.internal.tenant_data.UserService") as mock_user_cls,
        ):
            mock_org_cls.return_value.get_organization = AsyncMock(return_value=org)
            mock_user_cls.return_value.list_users = AsyncMock(return_value=([_mock_user()], 1))
            response = create_client.get(f"/tenant/{org.id}/users")

        assert response.status_code == 200
        data = response.json()["data"]
        assert "items" in data
        assert "pagination" in data
        assert data["pagination"]["total_count"] == 1

    def test_pagination_params_passed(self, create_client) -> None:
        org = _mock_organization()
        with (
            patch(
                "src.user_management.api.internal.tenant_data.OrganizationService"
            ) as mock_org_cls,
            patch(
                "src.user_management.api.internal.tenant_data.set_tenant_context",
                new_callable=AsyncMock,
            ),
            patch("src.user_management.api.internal.tenant_data.UserService") as mock_user_cls,
        ):
            mock_org_cls.return_value.get_organization = AsyncMock(return_value=org)
            mock_user_cls.return_value.list_users = AsyncMock(return_value=([], 0))
            response = create_client.get(f"/tenant/{org.id}/users?page=2&page_size=10")

        assert response.status_code == 200
        data = response.json()["data"]
        assert data["pagination"]["page"] == 2
        assert data["pagination"]["page_size"] == 10


class TestGetTenantUser:
    """Tests for GET /tenant/{organization_id}/users/{user_id}."""

    def test_success_returns_200(self, create_client) -> None:
        org = _mock_organization()
        user = _mock_user()
        with (
            patch(
                "src.user_management.api.internal.tenant_data.OrganizationService"
            ) as mock_org_cls,
            patch(
                "src.user_management.api.internal.tenant_data.set_tenant_context",
                new_callable=AsyncMock,
            ),
            patch("src.user_management.api.internal.tenant_data.UserService") as mock_user_cls,
        ):
            mock_org_cls.return_value.get_organization = AsyncMock(return_value=org)
            mock_user_cls.return_value.get_user = AsyncMock(return_value=user)
            response = create_client.get(f"/tenant/{org.id}/users/{user.id}")

        assert response.status_code == 200
        body = response.json()["data"]
        assert body["id"] == str(user.id)
        assert body["email"] == user.email


class TestListTenantRoles:
    """Tests for GET /tenant/{organization_id}/roles."""

    def test_success_returns_paginated(self, create_client) -> None:
        org = _mock_organization()
        with (
            patch(
                "src.user_management.api.internal.tenant_data.OrganizationService"
            ) as mock_org_cls,
            patch(
                "src.user_management.api.internal.tenant_data.set_tenant_context",
                new_callable=AsyncMock,
            ),
            patch("src.user_management.api.internal.tenant_data.RoleService") as mock_role_cls,
        ):
            mock_org_cls.return_value.get_organization = AsyncMock(return_value=org)
            mock_role_cls.return_value.list_roles = AsyncMock(return_value=([_mock_role()], 1))
            response = create_client.get(f"/tenant/{org.id}/roles")

        assert response.status_code == 200
        data = response.json()["data"]
        assert "items" in data
        assert "pagination" in data
        assert data["pagination"]["total_count"] == 1


class TestGetTenantRole:
    """Tests for GET /tenant/{organization_id}/roles/{role_id}."""

    def test_success_returns_200(self, create_client) -> None:
        org = _mock_organization()
        role = _mock_role()
        with (
            patch(
                "src.user_management.api.internal.tenant_data.OrganizationService"
            ) as mock_org_cls,
            patch(
                "src.user_management.api.internal.tenant_data.set_tenant_context",
                new_callable=AsyncMock,
            ),
            patch("src.user_management.api.internal.tenant_data.RoleService") as mock_role_cls,
        ):
            mock_org_cls.return_value.get_organization = AsyncMock(return_value=org)
            mock_role_cls.return_value.get_role = AsyncMock(return_value=role)
            response = create_client.get(f"/tenant/{org.id}/roles/{role.id}")

        assert response.status_code == 200
        body = response.json()["data"]
        assert body["id"] == str(role.id)
        assert body["name"] == role.name


class TestListTenantFacilities:
    """Tests for GET /tenant/{organization_id}/facilities."""

    def test_success_returns_paginated(self, create_client) -> None:
        org = _mock_organization()
        with (
            patch(
                "src.user_management.api.internal.tenant_data.OrganizationService"
            ) as mock_org_cls,
            patch(
                "src.user_management.api.internal.tenant_data.set_tenant_context",
                new_callable=AsyncMock,
            ),
            patch(
                "src.user_management.api.internal.tenant_data.FacilityService"
            ) as mock_facility_cls,
        ):
            mock_org_cls.return_value.get_organization = AsyncMock(return_value=org)
            mock_facility_cls.return_value.list_facilities = AsyncMock(
                return_value=([_mock_facility()], 1)
            )
            response = create_client.get(f"/tenant/{org.id}/facilities")

        assert response.status_code == 200
        data = response.json()["data"]
        assert "items" in data
        assert "pagination" in data
        assert data["pagination"]["total_count"] == 1


class TestGetTenantFacility:
    """Tests for GET /tenant/{organization_id}/facilities/{facility_id}."""

    def test_success_returns_200(self, create_client) -> None:
        org = _mock_organization()
        facility = _mock_facility()
        with (
            patch(
                "src.user_management.api.internal.tenant_data.OrganizationService"
            ) as mock_org_cls,
            patch(
                "src.user_management.api.internal.tenant_data.set_tenant_context",
                new_callable=AsyncMock,
            ),
            patch(
                "src.user_management.api.internal.tenant_data.FacilityService"
            ) as mock_facility_cls,
        ):
            mock_org_cls.return_value.get_organization = AsyncMock(return_value=org)
            mock_facility_cls.return_value.get_facility = AsyncMock(return_value=facility)
            response = create_client.get(f"/tenant/{org.id}/facilities/{facility.id}")

        assert response.status_code == 200
        body = response.json()["data"]
        assert body["id"] == str(facility.id)
        assert body["name"] == facility.name


class TestListTenantAuditLogs:
    """Tests for GET /tenant/{organization_id}/audit-logs."""

    def test_success_returns_paginated(self, create_client) -> None:
        org = _mock_organization()
        log = _mock_audit_log()
        with (
            patch(
                "src.user_management.api.internal.tenant_data.OrganizationService"
            ) as mock_org_cls,
            patch(
                "src.user_management.api.internal.tenant_data.set_tenant_context",
                new_callable=AsyncMock,
            ),
        ):
            mock_org_cls.return_value.get_organization = AsyncMock(return_value=org)

            with (
                patch("src.user_management.api.internal.tenant_data.select"),
                patch("src.user_management.api.internal.tenant_data.func"),
            ):
                session_mock = AsyncMock()

                # Mock count result
                count_result = MagicMock()
                count_result.scalar_one.return_value = 1

                # Mock data result
                data_result = MagicMock()
                data_result.scalars.return_value.all.return_value = [log]

                session_mock.execute = AsyncMock(side_effect=[count_result, data_result])

                async def _mock_session_gen() -> AsyncGenerator[AsyncMock, None]:
                    yield session_mock

                create_client.app.dependency_overrides[get_session] = _mock_session_gen

                response = create_client.get(f"/tenant/{org.id}/audit-logs")

        assert response.status_code == 200
        data = response.json()["data"]
        assert "items" in data
        assert "pagination" in data

    def test_filter_by_action(self, create_client) -> None:
        org = _mock_organization()
        log = _mock_audit_log()
        with (
            patch(
                "src.user_management.api.internal.tenant_data.OrganizationService"
            ) as mock_org_cls,
            patch(
                "src.user_management.api.internal.tenant_data.set_tenant_context",
                new_callable=AsyncMock,
            ),
        ):
            mock_org_cls.return_value.get_organization = AsyncMock(return_value=org)

            with (
                patch("src.user_management.api.internal.tenant_data.select"),
                patch("src.user_management.api.internal.tenant_data.func"),
            ):
                session_mock = AsyncMock()
                count_result = MagicMock()
                count_result.scalar_one.return_value = 1
                data_result = MagicMock()
                data_result.scalars.return_value.all.return_value = [log]
                session_mock.execute = AsyncMock(side_effect=[count_result, data_result])

                async def _mock_session_gen() -> AsyncGenerator[AsyncMock, None]:
                    yield session_mock

                create_client.app.dependency_overrides[get_session] = _mock_session_gen

                response = create_client.get(f"/tenant/{org.id}/audit-logs?action=CREATE")

        assert response.status_code == 200
        data = response.json()["data"]
        assert "items" in data
        assert data["pagination"]["total_count"] == 1

    def test_filter_by_resource_type(self, create_client) -> None:
        org = _mock_organization()
        with (
            patch(
                "src.user_management.api.internal.tenant_data.OrganizationService"
            ) as mock_org_cls,
            patch(
                "src.user_management.api.internal.tenant_data.set_tenant_context",
                new_callable=AsyncMock,
            ),
        ):
            mock_org_cls.return_value.get_organization = AsyncMock(return_value=org)

            with (
                patch("src.user_management.api.internal.tenant_data.select"),
                patch("src.user_management.api.internal.tenant_data.func"),
            ):
                session_mock = AsyncMock()
                count_result = MagicMock()
                count_result.scalar_one.return_value = 0
                data_result = MagicMock()
                data_result.scalars.return_value.all.return_value = []
                session_mock.execute = AsyncMock(side_effect=[count_result, data_result])

                async def _mock_session_gen() -> AsyncGenerator[AsyncMock, None]:
                    yield session_mock

                create_client.app.dependency_overrides[get_session] = _mock_session_gen

                response = create_client.get(f"/tenant/{org.id}/audit-logs?resource_type=user")

        assert response.status_code == 200
        data = response.json()["data"]
        assert data["pagination"]["total_count"] == 0


class TestConsentDependency:
    """Tests for the _verify_consent_and_scope_session dependency."""

    def test_sets_tenant_context_on_consent(self, create_client) -> None:
        org = _mock_organization(allow_access=True)
        with (
            patch("src.user_management.api.internal.tenant_data.OrganizationService") as mock_cls,
            patch(
                "src.user_management.api.internal.tenant_data.set_tenant_context",
                new_callable=AsyncMock,
            ) as mock_set_context,
        ):
            mock_cls.return_value.get_organization = AsyncMock(return_value=org)
            create_client.get(f"/tenant/{org.id}")

        mock_set_context.assert_called_once()
