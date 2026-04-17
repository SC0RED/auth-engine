"""Tests for tenant screen router endpoints."""

from collections.abc import AsyncGenerator, Generator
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
from src.exceptions import AppError
from src.user_management.api.tenant.dependencies import get_tenant_scoped_session
from src.user_management.api.tenant.screens import router


def _mock_user_claims() -> UserClaims:
    return UserClaims(
        sub="cognito-sub-123",
        email="test@example.com",
        cognito_username="testuser",
        user_id=uuid4(),
        organization_id=uuid4(),
        role_id=uuid4(),
    )


def _mock_screen() -> MagicMock:
    screen = MagicMock()
    screen.id = uuid4()
    screen.code = "tenant_users"
    screen.name = "Tenant Users"
    screen.module = "user_management"
    screen.description = "User management screen"
    screen.is_internal = False
    screen.is_active = True
    screen.display_order = 1
    screen.created_at = datetime.now(UTC)
    screen.updated_at = datetime.now(UTC)
    return screen


@pytest.fixture(autouse=True)
def _bypass_permission_check() -> Generator[None, None, None]:
    """Bypass permission enforcement in router tests."""
    with patch(
        "src.core.middleware.permissions.load_user_permissions",
        new_callable=AsyncMock,
        return_value={("*", "*")},
    ):
        yield


@pytest.fixture
def mock_session() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def create_app(mock_session) -> FastAPI:
    test_app = FastAPI()

    async def _mock_session() -> AsyncGenerator[AsyncMock, None]:
        yield mock_session

    test_app.dependency_overrides[get_tenant_scoped_session] = _mock_session
    test_app.dependency_overrides[get_session] = _mock_session
    test_app.dependency_overrides[get_current_user] = _mock_user_claims
    test_app.include_router(router)

    @test_app.exception_handler(AppError)
    async def _handle_app_error(request, exc) -> JSONResponse:
        return JSONResponse(status_code=exc.http_status, content=exc.to_dict())

    return test_app


@pytest.fixture
def create_client(create_app) -> TestClient:
    return TestClient(create_app)


class TestListScreens:
    """Tests for GET /screens."""

    def test_list_screens_returns_200(self, create_client, mock_session) -> None:
        mock_result = MagicMock()
        mock_scalars = MagicMock()
        mock_scalars.all.return_value = [_mock_screen()]
        mock_result.scalars.return_value = mock_scalars
        mock_session.execute = AsyncMock(return_value=mock_result)

        response = create_client.get("/screens")

        assert response.status_code == 200
        data = response.json()["data"]
        assert "items" in data
        assert "total" in data

    def test_list_screens_empty_returns_200(self, create_client, mock_session) -> None:
        mock_result = MagicMock()
        mock_scalars = MagicMock()
        mock_scalars.all.return_value = []
        mock_result.scalars.return_value = mock_scalars
        mock_session.execute = AsyncMock(return_value=mock_result)

        response = create_client.get("/screens")

        assert response.status_code == 200
        data = response.json()["data"]
        assert data["items"] == []
        assert data["total"] == 0


class TestGetScreen:
    """Tests for GET /screens/{code}."""

    def test_get_screen_by_code_returns_200(self, create_client, mock_session) -> None:
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = _mock_screen()
        mock_session.execute = AsyncMock(return_value=mock_result)

        response = create_client.get("/screens/tenant_users")

        assert response.status_code == 200
        assert "data" in response.json()

    def test_get_nonexistent_screen_returns_404(self, create_client, mock_session) -> None:
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=mock_result)

        response = create_client.get("/screens/nonexistent")

        assert response.status_code == 404


class TestNoOrganizationId:
    """Tests for missing organization_id on tenant screen endpoints."""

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

        response = client.get("/screens")

        assert response.status_code == 403
