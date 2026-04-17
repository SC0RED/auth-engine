"""Tests for internal organization router endpoints."""

from collections.abc import AsyncGenerator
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
from src.user_management.api.internal.organizations import (
    _build_organization_service,
    _require_internal,
    router,
)
from src.user_management.services.organization_service import OrganizationService


def _mock_internal_user_claims() -> UserClaims:
    return UserClaims(
        sub="internal-sub",
        email="internal@app.io",
        cognito_username="internaluser",
        user_id=uuid4(),
        is_internal=True,
    )


def _mock_organization() -> MagicMock:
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


def _valid_organization_payload() -> dict[str, str]:
    return {
        "name": "New Org",
        "organization_type_id": str(uuid4()),
        "tenant_type": "SINGLE_FACILITY",
        "subscription_tier": "STARTER",
        "primary_contact_email": "admin@neworg.com",
    }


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
    async def _handle_app_error(request, exc) -> JSONResponse:
        return JSONResponse(status_code=exc.http_status, content=exc.to_dict())

    return test_app


@pytest.fixture
def create_client(create_app) -> TestClient:
    return TestClient(create_app)


class TestCreateOrganization:
    """Tests for POST /organizations."""

    def test_create_organization_success_returns_200(self, create_client) -> None:
        with patch(
            "src.user_management.api.internal.organizations._build_organization_service"
        ) as mock_build:
            mock_service = AsyncMock()
            mock_service.create_organization = AsyncMock(return_value=_mock_organization())
            mock_build.return_value = mock_service

            response = create_client.post(
                "/organizations",
                json=_valid_organization_payload(),
            )

        assert response.status_code == 200
        assert "data" in response.json()


class TestListOrganizations:
    """Tests for GET /organizations."""

    def test_list_organizations_success_returns_paginated(self, create_client) -> None:
        with patch(
            "src.user_management.api.internal.organizations._build_organization_service"
        ) as mock_build:
            mock_service = AsyncMock()
            mock_service.list_organizations = AsyncMock(return_value=([_mock_organization()], 1))
            mock_build.return_value = mock_service

            response = create_client.get("/organizations")

        assert response.status_code == 200
        data = response.json()["data"]
        assert "items" in data
        assert "pagination" in data


class TestGetOrganization:
    """Tests for GET /organizations/{organization_id}."""

    def test_get_organization_success_returns_200(self, create_client) -> None:
        organization_id = uuid4()

        with patch(
            "src.user_management.api.internal.organizations._build_organization_service"
        ) as mock_build:
            mock_service = AsyncMock()
            mock_service.get_organization = AsyncMock(return_value=_mock_organization())
            mock_build.return_value = mock_service

            response = create_client.get(f"/organizations/{organization_id}")

        assert response.status_code == 200
        assert "data" in response.json()


class TestUpdateOrganization:
    """Tests for PATCH /organizations/{organization_id}."""

    def test_update_organization_success_returns_200(self, create_client) -> None:
        organization_id = uuid4()

        with patch(
            "src.user_management.api.internal.organizations._build_organization_service"
        ) as mock_build:
            mock_service = AsyncMock()
            mock_service.update_organization = AsyncMock(return_value=_mock_organization())
            mock_build.return_value = mock_service

            response = create_client.patch(
                f"/organizations/{organization_id}",
                json={"name": "Updated Org"},
            )

        assert response.status_code == 200
        assert "data" in response.json()


class TestUpdateOrganizationStatus:
    """Tests for PATCH /organizations/{organization_id}/status."""

    def test_update_organization_status_success_returns_200(self, create_client) -> None:
        organization_id = uuid4()

        with patch(
            "src.user_management.api.internal.organizations._build_organization_service"
        ) as mock_build:
            mock_service = AsyncMock()
            mock_service.update_status = AsyncMock(return_value=_mock_organization())
            mock_build.return_value = mock_service

            response = create_client.patch(
                f"/organizations/{organization_id}/status",
                json={"status": "suspended"},
            )

        assert response.status_code == 200
        assert "data" in response.json()


class TestNonInternalAccess:
    """Tests for non-internal user access."""

    def test_create_organization_non_internal_returns_403(self, create_app) -> None:
        def _non_internal() -> UserClaims:
            return UserClaims(sub="tenant-sub", organization_id=uuid4())

        create_app.dependency_overrides[get_current_user] = _non_internal
        client = TestClient(create_app)

        response = client.post(
            "/organizations",
            json=_valid_organization_payload(),
        )

        assert response.status_code == 403


class TestBuildOrganizationService:
    """Tests for _build_organization_service helper."""

    def test_returns_organization_service(self) -> None:
        mock_session = AsyncMock()

        service = _build_organization_service(mock_session)

        assert isinstance(service, OrganizationService)


class TestRequireInternal:
    """Tests for _require_internal helper."""

    def test_passes_for_internal_user(self) -> None:
        user = _mock_internal_user_claims()

        _require_internal(user)

    def test_raises_for_non_internal_user(self) -> None:
        user = UserClaims(sub="tenant-sub", organization_id=uuid4())

        with pytest.raises(AuthorizationError, match="Internal access required"):
            _require_internal(user)
