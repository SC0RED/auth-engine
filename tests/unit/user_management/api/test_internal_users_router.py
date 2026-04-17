"""Tests for internal user router endpoints."""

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
from src.user_management.api.internal.users import router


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


def _mock_user():
    user = MagicMock()
    user.id = uuid4()
    user.email = "user@test.com"
    user.username = "testuser"
    user.name = "Test User"
    user.title = "Developer"
    user.organization_id = uuid4()
    user.role_id = uuid4()
    user.facility_access = None
    user.has_all_facility_access = False
    user.status = "active"
    user.is_active = True
    user.is_internal = False
    user.authentication_provider = "cognito"
    user.last_login_at = None
    user.created_at = datetime.now(UTC)
    user.updated_at = datetime.now(UTC)
    return user


def _valid_user_create_payload():
    return {
        "email": "user@test.com",
        "username": "testuser",
        "password": "SecureP@ssw0rd",
        "name": "Test User",
        "title": "Developer",
        "role_id": str(uuid4()),
        "facility_access": [],
        "force_password_change": True,
    }


def _valid_user_invite_payload():
    return {
        "email": "user@test.com",
        "username": "testuser",
        "name": "Test User",
        "title": "Developer",
        "role_id": str(uuid4()),
        "facility_access": [],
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


class TestListUsers:
    """Tests for GET /users."""

    def test_list_users_success_returns_200(self, create_client) -> None:
        with patch("src.user_management.api.internal.users._build_user_service") as mock_build:
            mock_service = AsyncMock()
            users = [_mock_user() for _ in range(3)]
            mock_service.list_users = AsyncMock(return_value=(users, 3))
            mock_build.return_value = mock_service

            response = create_client.get("/users")

            assert response.status_code == 200
            data = response.json()
            assert len(data["data"]["items"]) == 3
            assert data["data"]["pagination"]["total_count"] == 3

    def test_list_users_requires_internal_access(self, create_app) -> None:
        create_app.dependency_overrides[get_current_user] = _mock_tenant_user_claims
        client = TestClient(create_app)

        response = client.get("/users")

        assert response.status_code == 403


class TestCreateUserDirect:
    """Tests for POST /users."""

    def test_create_user_direct_success_returns_200(self, create_client) -> None:
        org_id = uuid4()
        with patch("src.user_management.api.internal.users._build_user_service") as mock_build:
            mock_service = AsyncMock()
            mock_service.create_user_direct = AsyncMock(return_value=_mock_user())
            mock_build.return_value = mock_service

            response = create_client.post(
                f"/users?organization_id={org_id}", json=_valid_user_create_payload()
            )

            assert response.status_code == 200
            data = response.json()
            assert "id" in data["data"]

    def test_create_user_direct_requires_internal_access(self, create_app) -> None:
        create_app.dependency_overrides[get_current_user] = _mock_tenant_user_claims
        client = TestClient(create_app)
        org_id = uuid4()

        response = client.post(
            f"/users?organization_id={org_id}", json=_valid_user_create_payload()
        )

        assert response.status_code == 403


class TestCreateUserInvitation:
    """Tests for POST /users/invite."""

    def test_create_user_invitation_success_returns_200(self, create_client) -> None:
        org_id = uuid4()
        with patch("src.user_management.api.internal.users._build_user_service") as mock_build:
            mock_service = AsyncMock()
            mock_service.create_user_invitation = AsyncMock(return_value=(_mock_user(), "token123"))
            mock_build.return_value = mock_service

            response = create_client.post(
                f"/users/invite?organization_id={org_id}",
                json=_valid_user_invite_payload(),
            )

            assert response.status_code == 200
            data = response.json()
            assert "id" in data["data"]

    def test_create_user_invitation_requires_internal_access(self, create_app) -> None:
        create_app.dependency_overrides[get_current_user] = _mock_tenant_user_claims
        client = TestClient(create_app)
        org_id = uuid4()

        response = client.post(
            f"/users/invite?organization_id={org_id}",
            json=_valid_user_invite_payload(),
        )

        assert response.status_code == 403


class TestGetUser:
    """Tests for GET /users/{user_id}."""

    def test_get_user_success_returns_200(self, create_client) -> None:
        user_id = uuid4()
        with patch("src.user_management.api.internal.users._build_user_service") as mock_build:
            mock_service = AsyncMock()
            mock_service.get_user = AsyncMock(return_value=_mock_user())
            mock_build.return_value = mock_service

            response = create_client.get(f"/users/{user_id}")

            assert response.status_code == 200
            data = response.json()
            assert "id" in data["data"]

    def test_get_user_requires_internal_access(self, create_app) -> None:
        create_app.dependency_overrides[get_current_user] = _mock_tenant_user_claims
        client = TestClient(create_app)
        user_id = uuid4()

        response = client.get(f"/users/{user_id}")

        assert response.status_code == 403


class TestUpdateUser:
    """Tests for PATCH /users/{user_id}."""

    def test_update_user_success_returns_200(self, create_client) -> None:
        user_id = uuid4()
        with patch("src.user_management.api.internal.users._build_user_service") as mock_build:
            mock_service = AsyncMock()
            mock_service.update_user = AsyncMock(return_value=_mock_user())
            mock_build.return_value = mock_service

            response = create_client.patch(f"/users/{user_id}", json={"name": "Updated Name"})

            assert response.status_code == 200
            data = response.json()
            assert "id" in data["data"]

    def test_update_user_requires_internal_access(self, create_app) -> None:
        create_app.dependency_overrides[get_current_user] = _mock_tenant_user_claims
        client = TestClient(create_app)
        user_id = uuid4()

        response = client.patch(f"/users/{user_id}", json={"name": "Updated Name"})

        assert response.status_code == 403


class TestDeactivateUser:
    """Tests for DELETE /users/{user_id}."""

    def test_deactivate_user_success_returns_200(self, create_client) -> None:
        user_id = uuid4()
        with patch("src.user_management.api.internal.users._build_user_service") as mock_build:
            mock_service = AsyncMock()
            deactivated = _mock_user()
            deactivated.status = "deactivated"
            deactivated.is_active = False
            mock_service.deactivate_user = AsyncMock(return_value=deactivated)
            mock_build.return_value = mock_service

            response = create_client.delete(f"/users/{user_id}")

            assert response.status_code == 200
            data = response.json()
            assert "id" in data["data"]

    def test_deactivate_user_requires_internal_access(self, create_app) -> None:
        create_app.dependency_overrides[get_current_user] = _mock_tenant_user_claims
        client = TestClient(create_app)
        user_id = uuid4()

        response = client.delete(f"/users/{user_id}")

        assert response.status_code == 403


class TestAssignRole:
    """Tests for PATCH /users/{user_id}/role."""

    def test_assign_role_success_returns_200(self, create_client) -> None:
        user_id = uuid4()
        role_id = uuid4()
        with patch("src.user_management.api.internal.users._build_user_service") as mock_build:
            mock_service = AsyncMock()
            mock_service.assign_role = AsyncMock(return_value=_mock_user())
            mock_build.return_value = mock_service

            response = create_client.patch(f"/users/{user_id}/role", json={"role_id": str(role_id)})

            assert response.status_code == 200
            data = response.json()
            assert "id" in data["data"]

    def test_assign_role_requires_internal_access(self, create_app) -> None:
        create_app.dependency_overrides[get_current_user] = _mock_tenant_user_claims
        client = TestClient(create_app)
        user_id = uuid4()
        role_id = uuid4()

        response = client.patch(f"/users/{user_id}/role", json={"role_id": str(role_id)})

        assert response.status_code == 403


class TestAssignFacilityAccess:
    """Tests for PATCH /users/{user_id}/facilities."""

    def test_assign_facility_access_success_returns_200(self, create_client) -> None:
        user_id = uuid4()
        facility_ids = [uuid4(), uuid4()]
        with patch("src.user_management.api.internal.users._build_user_service") as mock_build:
            mock_service = AsyncMock()
            mock_service.assign_facility_access = AsyncMock(return_value=_mock_user())
            mock_build.return_value = mock_service

            response = create_client.patch(
                f"/users/{user_id}/facilities",
                json={"facility_access": [str(f) for f in facility_ids]},
            )

            assert response.status_code == 200
            data = response.json()
            assert "id" in data["data"]

    def test_assign_facility_access_requires_internal_access(self, create_app) -> None:
        create_app.dependency_overrides[get_current_user] = _mock_tenant_user_claims
        client = TestClient(create_app)
        user_id = uuid4()
        facility_ids = [uuid4(), uuid4()]

        response = client.patch(
            f"/users/{user_id}/facilities",
            json={"facility_access": [str(f) for f in facility_ids]},
        )

        assert response.status_code == 403
