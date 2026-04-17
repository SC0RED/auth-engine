"""Tests for tenant organization router endpoints."""

from collections.abc import Generator
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from src.auth.dependencies import get_current_user
from src.auth.models import UserClaims
from src.core.database.session import get_session
from src.exceptions import AuthorizationError, AppError
from src.user_management.api.tenant.organizations import (
    _build_management_config_service,
    _build_organization_service,
    _get_tenant_scoped_session,
    router,
)
from src.user_management.schemas.organization import ManagementConfigResponse
from src.user_management.services.management_config_service import ManagementConfigService
from src.user_management.services.organization_service import OrganizationService


def _mock_user_claims():
    return UserClaims(
        sub="cognito-sub-123",
        email="test@example.com",
        cognito_username="testuser",
        user_id=uuid4(),
        organization_id=uuid4(),
        role_id=uuid4(),
    )


def _mock_organization():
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
    org.allow_platform_admin_access = False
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


def _mock_management_config():
    return ManagementConfigResponse(
        organization_id=uuid4(),
        can_manage_child_roles=True,
        can_manage_child_users=False,
        can_view_child_dashboard=True,
        can_receive_child_alerts=False,
    )


@pytest.fixture(autouse=True)
def _bypass_permission_check() -> Generator[None, None, None]:
    """Bypass permission enforcement in router tests.

    Router tests verify handler logic, not permission enforcement.
    Permission enforcement has dedicated tests in test_permissions.py.
    """
    with patch(
        "src.core.middleware.permissions.load_user_permissions",
        new_callable=AsyncMock,
        return_value={("*", "*")},
    ):
        yield


@pytest.fixture
def create_app():
    test_app = FastAPI()
    mock_session = AsyncMock()

    async def _mock_session():
        yield mock_session

    test_app.dependency_overrides[_get_tenant_scoped_session] = _mock_session
    test_app.dependency_overrides[get_session] = _mock_session
    test_app.dependency_overrides[get_current_user] = _mock_user_claims
    test_app.include_router(router)

    @test_app.exception_handler(AppError)
    async def _handle_app_error(request, exc):
        return JSONResponse(status_code=exc.http_status, content=exc.to_dict())

    return test_app


@pytest.fixture
def create_client(create_app):
    return TestClient(create_app)


class TestGetMyOrganization:
    """Tests for GET /organizations/me."""

    def test_get_my_org_returns_org(self, create_client) -> None:
        with patch(
            "src.user_management.api.tenant.organizations._build_organization_service"
        ) as mock_build:
            mock_service = AsyncMock()
            mock_service.get_organization = AsyncMock(return_value=_mock_organization())
            mock_build.return_value = mock_service

            response = create_client.get("/organizations/me")

        assert response.status_code == 200
        assert "data" in response.json()


class TestUpdateMyOrganization:
    """Tests for PATCH /organizations/me."""

    def test_update_my_org_returns_updated(self, create_client) -> None:
        with patch(
            "src.user_management.api.tenant.organizations._build_organization_service"
        ) as mock_build:
            mock_service = AsyncMock()
            mock_service.update_organization = AsyncMock(return_value=_mock_organization())
            mock_build.return_value = mock_service

            response = create_client.patch(
                "/organizations/me",
                json={"name": "Updated Org"},
            )

        assert response.status_code == 200
        assert "data" in response.json()


class TestGetManagementConfig:
    """Tests for GET /organizations/me/management-config."""

    def test_get_management_config_returns_config(self, create_client) -> None:
        with patch(
            "src.user_management.api.tenant.organizations._build_management_config_service"
        ) as mock_build:
            mock_service = AsyncMock()
            mock_service.get_management_config = AsyncMock(return_value=_mock_management_config())
            mock_build.return_value = mock_service

            response = create_client.get("/organizations/me/management-config")

        assert response.status_code == 200
        assert "data" in response.json()


class TestUpdateManagementConfig:
    """Tests for PATCH /organizations/me/management-config."""

    def test_update_management_config_returns_updated(self, create_client) -> None:
        with patch(
            "src.user_management.api.tenant.organizations._build_management_config_service"
        ) as mock_build:
            mock_service = AsyncMock()
            mock_service.update_management_config = AsyncMock(
                return_value=_mock_management_config()
            )
            mock_build.return_value = mock_service

            response = create_client.patch(
                "/organizations/me/management-config",
                json={"can_manage_child_roles": True},
            )

        assert response.status_code == 200
        assert "data" in response.json()


class TestNoOrganizationId:
    """Tests for missing organization_id on tenant endpoints."""

    def test_no_org_id_returns_403(self, create_app) -> None:
        def _claims_without_org():
            return UserClaims(
                sub="cognito-sub-123",
                email="test@example.com",
                cognito_username="testuser",
                user_id=uuid4(),
                organization_id=None,
                role_id=uuid4(),
            )

        create_app.dependency_overrides[get_current_user] = _claims_without_org
        client = TestClient(create_app)

        response = client.get("/organizations/me")

        assert response.status_code == 403


class TestBuildOrganizationService:
    """Tests for _build_organization_service helper."""

    def test_returns_organization_service(self) -> None:
        mock_session = AsyncMock()

        service = _build_organization_service(mock_session)

        assert isinstance(service, OrganizationService)


class TestBuildManagementConfigService:
    """Tests for _build_management_config_service helper."""

    def test_returns_management_config_service(self) -> None:
        mock_session = AsyncMock()

        service = _build_management_config_service(mock_session)

        assert isinstance(service, ManagementConfigService)


class TestGetTenantScopedSession:
    """Tests for _get_tenant_scoped_session helper."""

    @pytest.mark.asyncio
    async def test_sets_tenant_context_and_returns_session(self) -> None:
        mock_session = AsyncMock()
        user = _mock_user_claims()

        with patch("src.user_management.api.tenant.organizations.set_tenant_context") as mock_set:
            result = await _get_tenant_scoped_session(
                session=mock_session,
                user=user,
            )

        assert result is mock_session
        mock_set.assert_called_once()

    @pytest.mark.asyncio
    async def test_raises_403_when_no_organization_id(self) -> None:
        mock_session = AsyncMock()
        user = UserClaims(
            sub="cognito-sub-123",
            email="test@example.com",
            cognito_username="testuser",
            user_id=uuid4(),
            organization_id=None,
            role_id=uuid4(),
        )

        with pytest.raises(AuthorizationError):
            await _get_tenant_scoped_session(session=mock_session, user=user)
