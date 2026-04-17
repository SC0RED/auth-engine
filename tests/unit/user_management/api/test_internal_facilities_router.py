"""Tests for internal facility router endpoints."""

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
from src.core.database.session import get_session
from src.exceptions import AuthorizationError, AppError
from src.user_management.api.internal.facilities import (
    _build_facility_service,
    _require_internal,
    router,
)
from src.user_management.services.facility_service import FacilityService


def _mock_internal_user_claims():
    return UserClaims(
        sub="internal-sub",
        email="internal@app.io",
        cognito_username="internaluser",
        user_id=uuid4(),
        is_internal=True,
    )


def _mock_facility():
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


def _valid_facility_payload():
    return {
        "name": "Main Facility",
        "organization_id": str(uuid4()),
        "facility_type": "acute_care",
        "address_line_1": "123 Main St",
        "city": "New York",
        "state_province": "NY",
        "postal_code": "10001",
        "country": "US",
    }


@pytest.fixture
def create_app():
    test_app = FastAPI()
    mock_session = AsyncMock()

    async def _mock_session():
        yield mock_session

    test_app.dependency_overrides[get_session] = _mock_session
    test_app.dependency_overrides[get_current_user] = _mock_internal_user_claims
    test_app.include_router(router)

    @test_app.exception_handler(AppError)
    async def _handle_app_error(request, exc):
        return JSONResponse(status_code=exc.http_status, content=exc.to_dict())

    return test_app


@pytest.fixture
def create_client(create_app):
    return TestClient(create_app)


class TestCreateFacility:
    """Tests for POST /facilities."""

    def test_create_facility_success_returns_200(self, create_client) -> None:
        with patch(
            "src.user_management.api.internal.facilities._build_facility_service"
        ) as mock_build:
            mock_service = AsyncMock()
            mock_service.create_facility = AsyncMock(return_value=_mock_facility())
            mock_build.return_value = mock_service

            response = create_client.post(
                "/facilities",
                json=_valid_facility_payload(),
            )

        assert response.status_code == 200
        assert "data" in response.json()


class TestListFacilities:
    """Tests for GET /facilities."""

    def test_list_facilities_success_returns_paginated(self, create_client) -> None:
        with patch(
            "src.user_management.api.internal.facilities._build_facility_service"
        ) as mock_build:
            mock_service = AsyncMock()
            mock_service.list_facilities = AsyncMock(return_value=([_mock_facility()], 1))
            mock_build.return_value = mock_service

            response = create_client.get("/facilities")

        assert response.status_code == 200
        data = response.json()["data"]
        assert "items" in data
        assert "pagination" in data

    def test_list_facilities_with_organization_id_returns_paginated(self, create_client) -> None:
        organization_id = uuid4()

        with patch(
            "src.user_management.api.internal.facilities._build_facility_service"
        ) as mock_build:
            mock_service = AsyncMock()
            mock_service.list_facilities = AsyncMock(return_value=([_mock_facility()], 1))
            mock_build.return_value = mock_service

            response = create_client.get(f"/facilities?organization_id={organization_id}")

        assert response.status_code == 200
        data = response.json()["data"]
        assert "items" in data
        assert "pagination" in data


class TestGetFacility:
    """Tests for GET /facilities/{facility_id}."""

    def test_get_facility_success_returns_200(self, create_client) -> None:
        facility_id = uuid4()

        with patch(
            "src.user_management.api.internal.facilities._build_facility_service"
        ) as mock_build:
            mock_service = AsyncMock()
            mock_service.get_facility = AsyncMock(return_value=_mock_facility())
            mock_build.return_value = mock_service

            response = create_client.get(f"/facilities/{facility_id}")

        assert response.status_code == 200
        assert "data" in response.json()


class TestUpdateFacility:
    """Tests for PATCH /facilities/{facility_id}."""

    def test_update_facility_success_returns_200(self, create_client) -> None:
        facility_id = uuid4()

        with patch(
            "src.user_management.api.internal.facilities._build_facility_service"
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


class TestDeactivateFacility:
    """Tests for deactivate endpoint."""

    def test_deactivate_facility_endpoint_not_found_returns_404(self, create_client) -> None:
        facility_id = uuid4()
        response = create_client.post(f"/facilities/{facility_id}/deactivate")
        assert response.status_code == 404


class TestNonInternalAccess:
    """Tests for non-internal user access."""

    def test_create_facility_non_internal_returns_403(self, create_app) -> None:
        def _non_internal():
            return UserClaims(sub="tenant-sub", organization_id=uuid4())

        create_app.dependency_overrides[get_current_user] = _non_internal
        client = TestClient(create_app)

        response = client.post(
            "/facilities",
            json=_valid_facility_payload(),
        )

        assert response.status_code == 403


class TestBuildFacilityService:
    """Tests for _build_facility_service helper."""

    @patch("src.user_management.api.internal.facilities.boto3")
    def test_returns_facility_service(self, mock_boto3) -> None:
        mock_session = AsyncMock()

        service = _build_facility_service(mock_session)

        assert isinstance(service, FacilityService)

    @patch("src.user_management.api.internal.facilities.boto3")
    def test_passes_location_client_to_service(self, mock_boto3) -> None:
        mock_session = AsyncMock()
        mock_location_client = MagicMock()
        mock_boto3.client.return_value = mock_location_client

        service = _build_facility_service(mock_session)

        mock_boto3.client.assert_called_once_with("location")
        assert service._location_client is mock_location_client


class TestRequireInternal:
    """Tests for _require_internal helper."""

    def test_passes_for_internal_user(self) -> None:
        user = _mock_internal_user_claims()

        _require_internal(user)

    def test_raises_for_non_internal_user(self) -> None:
        user = UserClaims(sub="tenant-sub", organization_id=uuid4())

        with pytest.raises(AuthorizationError, match="Internal access required"):
            _require_internal(user)
