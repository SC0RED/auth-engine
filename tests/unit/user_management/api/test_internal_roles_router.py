"""Tests for internal role router endpoints."""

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
from src.user_management.api.internal.roles import _build_role_service, router
from src.user_management.services.role_service import RoleService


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


def _mock_role():
    role = MagicMock()
    role.id = uuid4()
    role.name = "Test Role"
    role.description = "Test role description"
    role.organization_id = uuid4()
    role.is_system_role = False
    role.is_internal = False
    role.status = "active"
    role.is_active = True
    role.created_at = datetime.now(UTC)
    role.updated_at = datetime.now(UTC)
    return role


def _valid_role_payload():
    return {
        "name": "Test Role",
        "description": "Test role description",
        "permissions": [
            {
                "screen_code": "dashboard",
                "can_view": True,
                "can_create": False,
                "can_edit": False,
                "can_delete": False,
            }
        ],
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


class TestListRoles:
    """Tests for GET /roles."""

    def test_list_roles_success_returns_200(self, create_client) -> None:
        with patch("src.user_management.api.internal.roles._build_role_service") as mock_build:
            mock_service = AsyncMock()
            roles = [_mock_role() for _ in range(3)]
            mock_service.list_roles = AsyncMock(return_value=(roles, 3))
            mock_build.return_value = mock_service

            response = create_client.get("/roles")

            assert response.status_code == 200
            data = response.json()
            assert len(data["data"]["items"]) == 3
            assert data["data"]["pagination"]["total_count"] == 3

    def test_list_roles_requires_internal_access(self, create_app) -> None:
        create_app.dependency_overrides[get_current_user] = _mock_tenant_user_claims
        client = TestClient(create_app)

        response = client.get("/roles")

        assert response.status_code == 403


class TestCreateRole:
    """Tests for POST /roles."""

    def test_create_role_success_returns_200(self, create_client) -> None:
        with patch("src.user_management.api.internal.roles._build_role_service") as mock_build:
            mock_service = AsyncMock()
            mock_service.create_role = AsyncMock(return_value=_mock_role())
            mock_build.return_value = mock_service

            response = create_client.post("/roles", json=_valid_role_payload())

            assert response.status_code == 200
            data = response.json()
            assert "id" in data["data"]

    def test_create_role_requires_internal_access(self, create_app) -> None:
        create_app.dependency_overrides[get_current_user] = _mock_tenant_user_claims
        client = TestClient(create_app)

        response = client.post("/roles", json=_valid_role_payload())

        assert response.status_code == 403


class TestGetRole:
    """Tests for GET /roles/{role_id}."""

    def test_get_role_success_returns_200(self, create_client) -> None:
        role_id = uuid4()
        with patch("src.user_management.api.internal.roles._build_role_service") as mock_build:
            mock_service = AsyncMock()
            mock_service.get_role = AsyncMock(return_value=_mock_role())
            mock_build.return_value = mock_service

            response = create_client.get(f"/roles/{role_id}")

            assert response.status_code == 200
            data = response.json()
            assert "id" in data["data"]

    def test_get_role_requires_internal_access(self, create_app) -> None:
        create_app.dependency_overrides[get_current_user] = _mock_tenant_user_claims
        client = TestClient(create_app)
        role_id = uuid4()

        response = client.get(f"/roles/{role_id}")

        assert response.status_code == 403


class TestUpdateRole:
    """Tests for PATCH /roles/{role_id}."""

    def test_update_role_success_returns_200(self, create_client) -> None:
        role_id = uuid4()
        with patch("src.user_management.api.internal.roles._build_role_service") as mock_build:
            mock_service = AsyncMock()
            mock_service.update_role = AsyncMock(return_value=_mock_role())
            mock_build.return_value = mock_service

            response = create_client.patch(f"/roles/{role_id}", json={"name": "Updated Role"})

            assert response.status_code == 200
            data = response.json()
            assert "id" in data["data"]

    def test_update_role_requires_internal_access(self, create_app) -> None:
        create_app.dependency_overrides[get_current_user] = _mock_tenant_user_claims
        client = TestClient(create_app)
        role_id = uuid4()

        response = client.patch(f"/roles/{role_id}", json={"name": "Updated Role"})

        assert response.status_code == 403


class TestDeleteRole:
    """Tests for DELETE /roles/{role_id}."""

    def test_delete_role_success_returns_200(self, create_client) -> None:
        role_id = uuid4()
        with patch("src.user_management.api.internal.roles._build_role_service") as mock_build:
            mock_service = AsyncMock()
            mock_service.delete_role = AsyncMock()
            mock_build.return_value = mock_service

            response = create_client.delete(f"/roles/{role_id}")

            assert response.status_code == 200
            data = response.json()
            assert "message" in data["data"]

    def test_delete_role_requires_internal_access(self, create_app) -> None:
        create_app.dependency_overrides[get_current_user] = _mock_tenant_user_claims
        client = TestClient(create_app)
        role_id = uuid4()

        response = client.delete(f"/roles/{role_id}")

        assert response.status_code == 403


class TestBuildRoleService:
    """Tests for _build_role_service helper."""

    def test_returns_role_service(self) -> None:
        mock_session = AsyncMock()

        service = _build_role_service(mock_session)

        assert isinstance(service, RoleService)
