"""Tests for internal onboarding router endpoint."""

from collections.abc import AsyncGenerator
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from src.auth.dependencies import get_current_user
from src.auth.models import UserClaims
from src.core.database.session import get_session
from src.exceptions import AuthorizationError, AppError
from src.user_management.api.internal.onboarding import (
    _build_onboarding_service,
    _require_internal,
    router,
)
from src.user_management.services.onboarding_service import OnboardingService


def _mock_internal_user_claims() -> UserClaims:
    return UserClaims(
        sub="internal-sub",
        email="internal@app.io",
        cognito_username="internaluser",
        user_id=uuid4(),
        is_internal=True,
    )


def _valid_onboarding_payload() -> dict[str, str]:
    return {
        "organization_name": "Acme Health",
        "organization_type_id": str(uuid4()),
        "tenant_type": "SINGLE_FACILITY",
        "subscription_tier": "STARTER",
        "facility_name": "Main Campus",
        "facility_type": "acute_care",
        "address_line_1": "123 Main St",
        "city": "New York",
        "state_province": "NY",
        "postal_code": "10001",
        "country": "US",
        "admin_email": "admin@acmehealth.com",
        "admin_name": "Admin User",
        "admin_username": "admin_acme",
    }


def _mock_onboarding_result() -> dict[str, UUID]:
    return {
        "organization_id": uuid4(),
        "facility_id": uuid4(),
        "admin_user_id": uuid4(),
        "admin_role_id": uuid4(),
        "viewer_role_id": uuid4(),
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


class TestOnboardOrganization:
    """Tests for POST /onboarding."""

    def test_onboard_organization_success_returns_200(self, create_client) -> None:
        with patch(
            "src.user_management.api.internal.onboarding._build_onboarding_service"
        ) as mock_build:
            mock_service = AsyncMock()
            mock_service.onboard_tenant = AsyncMock(return_value=_mock_onboarding_result())
            mock_build.return_value = mock_service

            response = create_client.post(
                "/onboarding",
                json=_valid_onboarding_payload(),
            )

        assert response.status_code == 200
        data = response.json()["data"]
        assert "organization_id" in data
        assert "facility_id" in data
        assert "admin_user_id" in data
        assert "admin_role_id" in data
        assert "viewer_role_id" in data

    def test_onboard_organization_missing_required_fields_returns_422(self, create_client) -> None:
        response = create_client.post("/onboarding", json={})

        assert response.status_code == 422


class TestNonInternalAccess:
    """Tests for non-internal user access."""

    def test_onboard_organization_non_internal_returns_403(self, create_app) -> None:
        def _non_internal() -> UserClaims:
            return UserClaims(sub="tenant-sub", organization_id=uuid4())

        create_app.dependency_overrides[get_current_user] = _non_internal
        client = TestClient(create_app)

        response = client.post(
            "/onboarding",
            json=_valid_onboarding_payload(),
        )

        assert response.status_code == 403


class TestBuildOnboardingService:
    """Tests for _build_onboarding_service helper."""

    @patch("src.user_management.api.internal.onboarding.boto3")
    @patch("src.user_management.services.cognito_service._boto3")
    @patch("src.user_management.api.internal.onboarding.get_settings")
    def test_returns_onboarding_service(
        self, mock_settings, mock_cognito_boto3, mock_boto3
    ) -> None:
        mock_settings.return_value.cognito_user_pool_id = "us-east-1_test"
        mock_settings.return_value.cognito_app_client_id = "test-client-id"
        mock_session = AsyncMock()

        service = _build_onboarding_service(mock_session)

        assert isinstance(service, OnboardingService)
        mock_boto3.client.assert_called_once_with("location")


class TestRequireInternal:
    """Tests for _require_internal helper."""

    def test_passes_for_internal_user(self) -> None:
        user = _mock_internal_user_claims()

        _require_internal(user)

    def test_raises_for_non_internal_user(self) -> None:
        user = UserClaims(sub="tenant-sub", organization_id=uuid4())

        with pytest.raises(AuthorizationError, match="Internal access required"):
            _require_internal(user)
