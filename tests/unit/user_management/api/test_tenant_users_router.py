"""Tests for tenant user router endpoints."""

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
from src.user_management.api.tenant.users import _build_user_service, router
from src.user_management.services.user_service import UserService


def _mock_user_claims() -> UserClaims:
    return UserClaims(
        sub="cognito-sub-123",
        email="test@example.com",
        cognito_username="testuser",
        user_id=uuid4(),
        organization_id=uuid4(),
        role_id=uuid4(),
    )


def _mock_user() -> MagicMock:
    user = MagicMock()
    user.id = uuid4()
    user.email = "user@example.com"
    user.username = "testuser"
    user.name = "Test User"
    user.title = None
    user.organization_id = uuid4()
    user.role_id = uuid4()
    user.facility_access = []
    user.has_all_facility_access = False
    user.status = "active"
    user.is_active = True
    user.is_internal = False
    user.authentication_provider = "cognito"
    user.last_login_at = None
    user.created_at = datetime.now(UTC)
    user.updated_at = datetime.now(UTC)
    return user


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


class TestListUsers:
    """Tests for GET /users."""

    def test_list_users_returns_paginated(self, create_client) -> None:
        with patch("src.user_management.api.tenant.users._build_user_service") as mock_build:
            mock_service = AsyncMock()
            mock_service.list_users = AsyncMock(return_value=([_mock_user()], 1))
            mock_build.return_value = mock_service

            response = create_client.get("/users")

        assert response.status_code == 200
        data = response.json()["data"]
        assert "items" in data
        assert "pagination" in data


class TestCreateUserDirect:
    """Tests for POST /users."""

    def test_create_user_direct_returns_200(self, create_client) -> None:
        with patch("src.user_management.api.tenant.users._build_user_service") as mock_build:
            mock_service = AsyncMock()
            mock_service.create_user_direct = AsyncMock(return_value=_mock_user())
            mock_build.return_value = mock_service

            response = create_client.post(
                "/users",
                json={
                    "email": "new@example.com",
                    "username": "newuser",
                    "name": "New User",
                    "role_id": str(uuid4()),
                    "password": "SecurePass123!",
                    "force_password_change": True,
                    "facility_access": [],
                },
            )

        assert response.status_code == 200
        assert "data" in response.json()

    def test_create_user_missing_fields_returns_422(self, create_client) -> None:
        response = create_client.post("/users", json={"name": "Incomplete"})

        assert response.status_code == 422


class TestCreateUserInvitation:
    """Tests for POST /users/invite."""

    def test_invite_user_returns_200(self, create_client) -> None:
        with patch("src.user_management.api.tenant.users._build_user_service") as mock_build:
            mock_service = AsyncMock()
            mock_service.create_user_invitation = AsyncMock(
                return_value=(_mock_user(), "invitation-token")
            )
            mock_build.return_value = mock_service

            response = create_client.post(
                "/users/invite",
                json={
                    "email": "invite@example.com",
                    "username": "inviteduser",
                    "name": "Invited User",
                    "role_id": str(uuid4()),
                    "facility_access": [],
                },
            )

        assert response.status_code == 200
        assert "data" in response.json()


class TestGetCurrentUserProfile:
    """Tests for GET /users/me."""

    def test_get_me_returns_200(self, create_client) -> None:
        with patch("src.user_management.api.tenant.users._build_user_service") as mock_build:
            mock_service = AsyncMock()
            mock_service.get_user = AsyncMock(return_value=_mock_user())
            mock_build.return_value = mock_service

            response = create_client.get("/users/me")

        assert response.status_code == 200
        assert "data" in response.json()

    def test_get_me_no_user_id_returns_403(self, create_app) -> None:
        def _claims_no_user_id() -> UserClaims:
            return UserClaims(
                sub="cognito-sub-123",
                email="test@example.com",
                cognito_username="testuser",
                user_id=None,
                organization_id=uuid4(),
                role_id=uuid4(),
            )

        create_app.dependency_overrides[get_current_user] = _claims_no_user_id
        client = TestClient(create_app)

        response = client.get("/users/me")

        assert response.status_code == 403


class TestUpdateCurrentUserProfile:
    """Tests for PATCH /users/me."""

    def test_update_me_returns_200(self, create_client) -> None:
        with patch("src.user_management.api.tenant.users._build_user_service") as mock_build:
            mock_service = AsyncMock()
            mock_service.update_user = AsyncMock(return_value=_mock_user())
            mock_build.return_value = mock_service

            response = create_client.patch(
                "/users/me",
                json={"name": "Updated Name"},
            )

        assert response.status_code == 200
        assert "data" in response.json()

    def test_update_me_no_user_id_returns_403(self, create_app) -> None:
        def _claims_no_user_id() -> UserClaims:
            return UserClaims(
                sub="cognito-sub-123",
                email="test@example.com",
                cognito_username="testuser",
                user_id=None,
                organization_id=uuid4(),
                role_id=uuid4(),
            )

        create_app.dependency_overrides[get_current_user] = _claims_no_user_id
        client = TestClient(create_app)

        response = client.patch("/users/me", json={"name": "Updated"})

        assert response.status_code == 403


class TestGetUser:
    """Tests for GET /users/{user_id}."""

    def test_get_user_by_id_returns_200(self, create_client) -> None:
        user_id = uuid4()

        with patch("src.user_management.api.tenant.users._build_user_service") as mock_build:
            mock_service = AsyncMock()
            mock_service.get_user = AsyncMock(return_value=_mock_user())
            mock_build.return_value = mock_service

            response = create_client.get(f"/users/{user_id}")

        assert response.status_code == 200
        assert "data" in response.json()

    def test_get_user_passes_organization_id(self, create_client) -> None:
        user_id = uuid4()

        with patch("src.user_management.api.tenant.users._build_user_service") as mock_build:
            mock_service = AsyncMock()
            mock_service.get_user = AsyncMock(return_value=_mock_user())
            mock_build.return_value = mock_service

            create_client.get(f"/users/{user_id}")

            mock_service.get_user.assert_called_once()
            call_kwargs = mock_service.get_user.call_args
            assert call_kwargs.kwargs.get("organization_id") is not None


class TestUpdateUser:
    """Tests for PATCH /users/{user_id}."""

    def test_update_user_returns_200(self, create_client) -> None:
        user_id = uuid4()

        with patch("src.user_management.api.tenant.users._build_user_service") as mock_build:
            mock_service = AsyncMock()
            mock_service.update_user = AsyncMock(return_value=_mock_user())
            mock_build.return_value = mock_service

            response = create_client.patch(
                f"/users/{user_id}",
                json={"name": "Admin Updated"},
            )

        assert response.status_code == 200
        assert "data" in response.json()

    def test_update_user_passes_organization_id(self, create_client) -> None:
        user_id = uuid4()

        with patch("src.user_management.api.tenant.users._build_user_service") as mock_build:
            mock_service = AsyncMock()
            mock_service.update_user = AsyncMock(return_value=_mock_user())
            mock_build.return_value = mock_service

            create_client.patch(
                f"/users/{user_id}",
                json={"name": "Admin Updated"},
            )

            mock_service.update_user.assert_called_once()
            call_kwargs = mock_service.update_user.call_args
            assert call_kwargs.kwargs.get("organization_id") is not None


class TestDeactivateUser:
    """Tests for DELETE /users/{user_id}."""

    def test_deactivate_user_returns_200(self, create_client) -> None:
        user_id = uuid4()

        with patch("src.user_management.api.tenant.users._build_user_service") as mock_build:
            mock_service = AsyncMock()
            mock_service.deactivate_user = AsyncMock(return_value=_mock_user())
            mock_build.return_value = mock_service

            response = create_client.delete(f"/users/{user_id}")

        assert response.status_code == 200
        assert "data" in response.json()

    def test_deactivate_user_passes_organization_id(self, create_client) -> None:
        user_id = uuid4()

        with patch("src.user_management.api.tenant.users._build_user_service") as mock_build:
            mock_service = AsyncMock()
            mock_service.deactivate_user = AsyncMock(return_value=_mock_user())
            mock_build.return_value = mock_service

            create_client.delete(f"/users/{user_id}")

            mock_service.deactivate_user.assert_called_once()
            call_kwargs = mock_service.deactivate_user.call_args
            assert call_kwargs.kwargs.get("organization_id") is not None


class TestAssignRole:
    """Tests for PATCH /users/{user_id}/role."""

    def test_assign_role_returns_200(self, create_client) -> None:
        user_id = uuid4()

        with patch("src.user_management.api.tenant.users._build_user_service") as mock_build:
            mock_service = AsyncMock()
            mock_service.assign_role = AsyncMock(return_value=_mock_user())
            mock_build.return_value = mock_service

            response = create_client.patch(
                f"/users/{user_id}/role",
                json={"role_id": str(uuid4())},
            )

        assert response.status_code == 200
        assert "data" in response.json()

    def test_assign_role_passes_organization_id(self, create_client) -> None:
        user_id = uuid4()

        with patch("src.user_management.api.tenant.users._build_user_service") as mock_build:
            mock_service = AsyncMock()
            mock_service.assign_role = AsyncMock(return_value=_mock_user())
            mock_build.return_value = mock_service

            create_client.patch(
                f"/users/{user_id}/role",
                json={"role_id": str(uuid4())},
            )

            mock_service.assign_role.assert_called_once()
            call_kwargs = mock_service.assign_role.call_args
            assert call_kwargs.kwargs.get("organization_id") is not None


class TestAssignFacilityAccess:
    """Tests for PATCH /users/{user_id}/facilities."""

    def test_assign_facility_access_returns_200(self, create_client) -> None:
        user_id = uuid4()

        with patch("src.user_management.api.tenant.users._build_user_service") as mock_build:
            mock_service = AsyncMock()
            mock_service.assign_facility_access = AsyncMock(return_value=_mock_user())
            mock_build.return_value = mock_service

            response = create_client.patch(
                f"/users/{user_id}/facilities",
                json={"facility_access": [str(uuid4())]},
            )

        assert response.status_code == 200
        assert "data" in response.json()

    def test_assign_facility_access_passes_organization_id(self, create_client) -> None:
        user_id = uuid4()

        with patch("src.user_management.api.tenant.users._build_user_service") as mock_build:
            mock_service = AsyncMock()
            mock_service.assign_facility_access = AsyncMock(return_value=_mock_user())
            mock_build.return_value = mock_service

            create_client.patch(
                f"/users/{user_id}/facilities",
                json={"facility_access": [str(uuid4())]},
            )

            mock_service.assign_facility_access.assert_called_once()
            call_kwargs = mock_service.assign_facility_access.call_args
            assert call_kwargs.kwargs.get("organization_id") is not None


class TestNoOrganizationId:
    """Tests for missing organization_id on tenant user endpoints."""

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

        response = client.get("/users")

        assert response.status_code == 403


class TestBuildUserService:
    """Tests for _build_user_service helper."""

    @patch("src.user_management.services.cognito_service._boto3")
    @patch("src.user_management.api.tenant.users.get_settings")
    def test_returns_user_service(self, mock_settings, mock_boto3) -> None:
        mock_settings.return_value.cognito_user_pool_id = "us-east-1_test"
        mock_settings.return_value.cognito_app_client_id = "test-client-id"
        mock_session = AsyncMock()

        service = _build_user_service(mock_session)

        assert isinstance(service, UserService)
