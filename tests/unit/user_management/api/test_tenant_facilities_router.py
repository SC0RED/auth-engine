"""Tests for tenant facility router endpoints."""

from collections.abc import AsyncGenerator, Generator
from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from src.auth.dependencies import get_current_user
from src.auth.models import UserClaims
from src.exceptions import AppError
from src.user_management.api.tenant.dependencies import get_tenant_scoped_session
from src.user_management.api.tenant.facilities import (
    _build_facility_service,
    router,
)
from src.user_management.services.facility_service import FacilityService

MOCK_ORG_ID = uuid4()


def _mock_user_claims() -> UserClaims:
    return UserClaims(
        sub="cognito-sub-123",
        email="test@example.com",
        cognito_username="testuser",
        user_id=uuid4(),
        organization_id=MOCK_ORG_ID,
        role_id=uuid4(),
    )


def _mock_facility() -> MagicMock:
    facility = MagicMock()
    facility.id = uuid4()
    facility.name = "Main Facility"
    facility.organization_id = uuid4()
    facility.facility_type = "acute_care"
    facility.address_line_1 = "123 Main St"
    facility.address_line_2 = None
    facility.city = "New York"
    facility.county = "New York County"
    facility.state_province = "NY"
    facility.postal_code = "10001"
    facility.country = "US"
    facility.latitude = Decimal("40.730610")
    facility.longitude = Decimal("-73.935242")
    facility.is_geocoded = True
    facility.timezone = "America/New_York"
    facility.status = "active"
    facility.is_active = True
    facility.attributes = None
    facility.created_at = datetime.now(UTC)
    facility.updated_at = datetime.now(UTC)
    return facility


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
def create_app() -> FastAPI:
    test_app = FastAPI()
    mock_session = AsyncMock()

    async def _mock_session() -> AsyncGenerator[AsyncMock, None]:
        yield mock_session

    test_app.dependency_overrides[get_tenant_scoped_session] = _mock_session
    test_app.dependency_overrides[get_current_user] = _mock_user_claims
    test_app.include_router(router)

    @test_app.exception_handler(AppError)
    async def _handle_app_error(request, exc) -> JSONResponse:
        return JSONResponse(status_code=exc.http_status, content=exc.to_dict())

    return test_app


@pytest.fixture
def create_client(create_app) -> TestClient:
    return TestClient(create_app)


def _valid_facility_payload(organization_id: str | None = None) -> dict[str, str]:
    return {
        "name": "Main Facility",
        "organization_id": organization_id or str(uuid4()),
        "facility_type": "acute_care",
        "address_line_1": "123 Main St",
        "city": "New York",
        "state_province": "NY",
        "postal_code": "10001",
        "country": "US",
    }


class TestCreateFacility:
    """Tests for POST /facilities."""

    def test_create_facility_success_returns_200(self, create_client) -> None:
        with patch(
            "src.user_management.api.tenant.facilities._build_facility_service"
        ) as mock_build:
            mock_service = AsyncMock()
            mock_service.create_facility = AsyncMock(return_value=_mock_facility())
            mock_build.return_value = mock_service

            response = create_client.post(
                "/facilities",
                json=_valid_facility_payload(organization_id=str(MOCK_ORG_ID)),
            )

        assert response.status_code == 200
        assert "data" in response.json()

    def test_create_facility_missing_name_returns_422(self, create_client) -> None:
        payload = _valid_facility_payload(organization_id=str(MOCK_ORG_ID))
        del payload["name"]

        response = create_client.post("/facilities", json=payload)

        assert response.status_code == 422


class TestListFacilities:
    """Tests for GET /facilities."""

    def test_list_facilities_success_returns_paginated(self, create_client) -> None:
        with patch(
            "src.user_management.api.tenant.facilities._build_facility_service"
        ) as mock_build:
            mock_service = AsyncMock()
            mock_service.list_facilities = AsyncMock(return_value=([_mock_facility()], 1))
            mock_build.return_value = mock_service

            response = create_client.get("/facilities")

        assert response.status_code == 200
        data = response.json()["data"]
        assert "items" in data
        assert "pagination" in data


class TestGetFacility:
    """Tests for GET /facilities/{facility_id}."""

    def test_get_facility_success_returns_200(self, create_client) -> None:
        facility_id = uuid4()

        with patch(
            "src.user_management.api.tenant.facilities._build_facility_service"
        ) as mock_build:
            mock_service = AsyncMock()
            mock_service.get_facility = AsyncMock(return_value=_mock_facility())
            mock_build.return_value = mock_service

            response = create_client.get(f"/facilities/{facility_id}")

        assert response.status_code == 200
        assert "data" in response.json()

    def test_get_facility_passes_organization_id(self, create_client) -> None:
        facility_id = uuid4()

        with patch(
            "src.user_management.api.tenant.facilities._build_facility_service"
        ) as mock_build:
            mock_service = AsyncMock()
            mock_service.get_facility = AsyncMock(return_value=_mock_facility())
            mock_build.return_value = mock_service

            create_client.get(f"/facilities/{facility_id}")

            mock_service.get_facility.assert_called_once()
            call_kwargs = mock_service.get_facility.call_args
            assert call_kwargs.kwargs.get("organization_id") is not None


class TestUpdateFacility:
    """Tests for PATCH /facilities/{facility_id}."""

    def test_update_facility_success_returns_200(self, create_client) -> None:
        facility_id = uuid4()

        with patch(
            "src.user_management.api.tenant.facilities._build_facility_service"
        ) as mock_build:
            mock_service = AsyncMock()
            mock_service.update_facility = AsyncMock(return_value=_mock_facility())
            mock_build.return_value = mock_service

            response = create_client.patch(
                f"/facilities/{facility_id}",
                json={"name": "Updated Facility"},
            )

        assert response.status_code == 200
        assert "data" in response.json()

    def test_update_facility_passes_organization_id(self, create_client) -> None:
        facility_id = uuid4()

        with patch(
            "src.user_management.api.tenant.facilities._build_facility_service"
        ) as mock_build:
            mock_service = AsyncMock()
            mock_service.update_facility = AsyncMock(return_value=_mock_facility())
            mock_build.return_value = mock_service

            create_client.patch(
                f"/facilities/{facility_id}",
                json={"name": "Updated Facility"},
            )

            mock_service.update_facility.assert_called_once()
            call_kwargs = mock_service.update_facility.call_args
            assert call_kwargs.kwargs.get("organization_id") is not None


class TestDeactivateFacility:
    """Tests for POST /facilities/{facility_id}/deactivate."""

    def test_deactivate_facility_success_returns_200(self, create_client) -> None:
        facility_id = uuid4()

        with patch(
            "src.user_management.api.tenant.facilities._build_facility_service"
        ) as mock_build:
            mock_service = AsyncMock()
            mock_service.deactivate_facility = AsyncMock(return_value=_mock_facility())
            mock_build.return_value = mock_service

            response = create_client.post(f"/facilities/{facility_id}/deactivate")

        assert response.status_code == 200
        assert "data" in response.json()

    def test_deactivate_facility_passes_organization_id(self, create_client) -> None:
        facility_id = uuid4()

        with patch(
            "src.user_management.api.tenant.facilities._build_facility_service"
        ) as mock_build:
            mock_service = AsyncMock()
            mock_service.deactivate_facility = AsyncMock(return_value=_mock_facility())
            mock_build.return_value = mock_service

            create_client.post(f"/facilities/{facility_id}/deactivate")

            mock_service.deactivate_facility.assert_called_once()
            call_kwargs = mock_service.deactivate_facility.call_args
            assert call_kwargs.kwargs.get("organization_id") is not None


class TestCrossTenantCreation:
    """Tests for cross-tenant facility creation."""

    def test_create_facility_different_org_returns_403(self, create_client) -> None:
        different_org_id = str(uuid4())
        payload = _valid_facility_payload(organization_id=different_org_id)

        response = create_client.post("/facilities", json=payload)

        assert response.status_code == 403


class TestNoOrganizationId:
    """Tests for missing organization_id on tenant facility endpoints."""

    def test_no_org_id_returns_403(self, create_app) -> None:
        def _claims_without_org() -> UserClaims:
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

        response = client.get("/facilities")

        assert response.status_code == 403


class TestBuildFacilityService:
    """Tests for _build_facility_service helper."""

    @patch("src.user_management.api.tenant.facilities.boto3")
    def test_returns_facility_service(self, mock_boto3) -> None:
        mock_session = AsyncMock()

        service = _build_facility_service(mock_session)

        assert isinstance(service, FacilityService)

    @patch("src.user_management.api.tenant.facilities.boto3")
    def test_passes_location_client_to_service(self, mock_boto3) -> None:
        mock_session = AsyncMock()
        mock_location_client = MagicMock()
        mock_boto3.client.return_value = mock_location_client

        service = _build_facility_service(mock_session)

        mock_boto3.client.assert_called_once_with("location")
        assert service._location_client is mock_location_client
