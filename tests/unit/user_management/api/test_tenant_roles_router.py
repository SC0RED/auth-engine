"""Tests for tenant role router endpoints."""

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
from src.user_management.api.tenant.roles import _build_role_service, router
from src.user_management.services.role_service import RoleService


def _mock_user_claims() -> UserClaims:
    return UserClaims(
        sub="cognito-sub-123",
        email="test@example.com",
        cognito_username="testuser",
        user_id=uuid4(),
        organization_id=uuid4(),
        role_id=uuid4(),
    )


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


def _mock_role_with_permissions() -> MagicMock:
    role = _mock_role()
    perm = MagicMock()
    perm.id = uuid4()
    perm.role_id = role.id
    perm.screen_code = "tenant_users"
    perm.can_view = True
    perm.can_create = True
    perm.can_edit = True
    perm.can_delete = False
    role.permissions = [perm]
    return role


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
def create_app() -> FastAPI:
    test_app = FastAPI()
    mock_session = AsyncMock()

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


class TestListRoles:
    """Tests for GET /roles."""

    def test_list_roles_returns_paginated(self, create_client) -> None:
        with patch("src.user_management.api.tenant.roles._build_role_service") as mock_build:
            mock_service = AsyncMock()
            mock_service.list_roles = AsyncMock(return_value=([_mock_role()], 1))
            mock_build.return_value = mock_service

            response = create_client.get("/roles")

        assert response.status_code == 200
        data = response.json()["data"]
        assert "items" in data
        assert "pagination" in data


class TestCreateRole:
    """Tests for POST /roles."""

    def test_create_role_success_returns_200(self, create_client) -> None:
        with patch("src.user_management.api.tenant.roles._build_role_service") as mock_build:
            mock_service = AsyncMock()
            mock_service.create_role = AsyncMock(return_value=_mock_role_with_permissions())
            mock_build.return_value = mock_service

            response = create_client.post(
                "/roles",
                json={
                    "name": "Custom Role",
                    "description": "A custom role",
                    "permissions": [
                        {
                            "screen_code": "tenant_users",
                            "can_view": True,
                            "can_create": True,
                            "can_edit": True,
                            "can_delete": False,
                        }
                    ],
                },
            )

        assert response.status_code == 200
        assert "data" in response.json()

    def test_create_role_missing_name_returns_422(self, create_client) -> None:
        response = create_client.post("/roles", json={"description": "No name"})

        assert response.status_code == 422


class TestGetRole:
    """Tests for GET /roles/{role_id}."""

    def test_get_role_returns_200(self, create_client) -> None:
        role_id = uuid4()

        with patch("src.user_management.api.tenant.roles._build_role_service") as mock_build:
            mock_service = AsyncMock()
            mock_service.get_role = AsyncMock(return_value=_mock_role())
            mock_build.return_value = mock_service

            response = create_client.get(f"/roles/{role_id}")

        assert response.status_code == 200
        assert "data" in response.json()

    def test_get_role_passes_organization_id(self, create_client) -> None:
        role_id = uuid4()

        with patch("src.user_management.api.tenant.roles._build_role_service") as mock_build:
            mock_service = AsyncMock()
            mock_service.get_role = AsyncMock(return_value=_mock_role())
            mock_build.return_value = mock_service

            create_client.get(f"/roles/{role_id}")

            mock_service.get_role.assert_called_once()
            call_kwargs = mock_service.get_role.call_args
            assert call_kwargs.kwargs.get("organization_id") is not None


class TestUpdateRole:
    """Tests for PATCH /roles/{role_id}."""

    def test_update_role_returns_200(self, create_client) -> None:
        role_id = uuid4()

        with patch("src.user_management.api.tenant.roles._build_role_service") as mock_build:
            mock_service = AsyncMock()
            mock_service.update_role = AsyncMock(return_value=_mock_role())
            mock_build.return_value = mock_service

            response = create_client.patch(
                f"/roles/{role_id}",
                json={"name": "Updated Role"},
            )

        assert response.status_code == 200
        assert "data" in response.json()

    def test_update_role_passes_organization_id(self, create_client) -> None:
        role_id = uuid4()

        with patch("src.user_management.api.tenant.roles._build_role_service") as mock_build:
            mock_service = AsyncMock()
            mock_service.update_role = AsyncMock(return_value=_mock_role())
            mock_build.return_value = mock_service

            create_client.patch(
                f"/roles/{role_id}",
                json={"name": "Updated Role"},
            )

            mock_service.update_role.assert_called_once()
            call_kwargs = mock_service.update_role.call_args
            assert call_kwargs.kwargs.get("organization_id") is not None


class TestDeleteRole:
    """Tests for DELETE /roles/{role_id}."""

    def test_delete_role_returns_200(self, create_client) -> None:
        role_id = uuid4()

        with patch("src.user_management.api.tenant.roles._build_role_service") as mock_build:
            mock_service = AsyncMock()
            mock_service.delete_role = AsyncMock(return_value=None)
            mock_build.return_value = mock_service

            response = create_client.delete(f"/roles/{role_id}")

        assert response.status_code == 200
        assert "data" in response.json()

    def test_delete_role_passes_organization_id(self, create_client) -> None:
        role_id = uuid4()

        with patch("src.user_management.api.tenant.roles._build_role_service") as mock_build:
            mock_service = AsyncMock()
            mock_service.delete_role = AsyncMock(return_value=None)
            mock_build.return_value = mock_service

            create_client.delete(f"/roles/{role_id}")

            mock_service.delete_role.assert_called_once()
            call_kwargs = mock_service.delete_role.call_args
            assert call_kwargs.kwargs.get("organization_id") is not None


class TestNoOrganizationId:
    """Tests for missing organization_id on tenant role endpoints."""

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

        response = client.get("/roles")

        assert response.status_code == 403


class TestBuildRoleService:
    """Tests for _build_role_service helper."""

    def test_returns_role_service(self) -> None:
        mock_session = AsyncMock()

        service = _build_role_service(mock_session)

        assert isinstance(service, RoleService)
