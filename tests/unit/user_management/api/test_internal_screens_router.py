"""Tests for internal screens router endpoints."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from src.auth.dependencies import get_current_user
from src.auth.models import UserClaims
from src.core.database.session import get_session
from src.exceptions import AppError
from src.user_management.api.internal.screens import router


def _mock_internal_user_claims():
    return UserClaims(
        sub="internal-sub",
        email="internal@app.io",
        cognito_username="internaluser",
        user_id=uuid4(),
        is_internal=True,
    )


def _mock_tenant_user_claims():
    return UserClaims(
        sub="tenant-sub",
        email="user@tenant.com",
        cognito_username="tenantuser",
        user_id=uuid4(),
        organization_id=uuid4(),
        is_internal=False,
    )


def _mock_screen(*, code: str = "internal_roles", is_internal: bool = True):
    screen = MagicMock()
    screen.id = uuid4()
    screen.code = code
    screen.name = "Roles"
    screen.description = "Manage internal platform roles"
    screen.module = "Platform Administration"
    screen.is_internal = is_internal
    screen.is_active = True
    screen.display_order = 1
    screen.created_at = datetime.now(UTC)
    screen.updated_at = datetime.now(UTC)
    return screen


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


class TestListInternalScreens:
    """Tests for GET /screens (internal)."""

    def test_list_screens_success_returns_200(self, create_app) -> None:
        screens = [
            _mock_screen(code="internal_roles"),
            _mock_screen(code="internal_users"),
            _mock_screen(code="internal_organizations"),
        ]

        mock_session = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = screens
        mock_session.execute = AsyncMock(return_value=mock_result)

        async def _session():
            yield mock_session

        create_app.dependency_overrides[get_session] = _session
        client = TestClient(create_app)

        response = client.get("/screens")

        assert response.status_code == 200
        data = response.json()
        assert len(data["data"]["items"]) == 3
        assert data["data"]["total"] == 3

    def test_list_screens_requires_internal_access(self, create_app) -> None:
        create_app.dependency_overrides[get_current_user] = _mock_tenant_user_claims
        client = TestClient(create_app)

        response = client.get("/screens")

        assert response.status_code == 403


class TestGetInternalScreen:
    """Tests for GET /screens/{code} (internal)."""

    def test_get_screen_success_returns_200(self, create_app) -> None:
        screen = _mock_screen(code="internal_roles")

        mock_session = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = screen
        mock_session.execute = AsyncMock(return_value=mock_result)

        async def _session():
            yield mock_session

        create_app.dependency_overrides[get_session] = _session
        client = TestClient(create_app)

        response = client.get("/screens/internal_roles")

        assert response.status_code == 200
        data = response.json()
        assert data["data"]["code"] == "internal_roles"

    def test_get_screen_not_found_returns_404(self, create_app) -> None:
        mock_session = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=mock_result)

        async def _session():
            yield mock_session

        create_app.dependency_overrides[get_session] = _session
        client = TestClient(create_app)

        response = client.get("/screens/nonexistent")

        assert response.status_code == 404

    def test_get_screen_requires_internal_access(self, create_app) -> None:
        create_app.dependency_overrides[get_current_user] = _mock_tenant_user_claims
        client = TestClient(create_app)

        response = client.get("/screens/internal_roles")

        assert response.status_code == 403
