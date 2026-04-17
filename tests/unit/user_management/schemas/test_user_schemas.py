"""Tests for user schemas."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from src.user_management.schemas.user import UserCreate, UserInviteRequest, UserResponse


class TestUserCreateUsernameValidation:
    """Tests for UserCreate.validate_username."""

    def test_valid_username(self) -> None:
        user = UserCreate(
            email="test@example.com",
            username="valid-user_123",
            name="Test User",
            role_id=uuid4(),
            password="SecurePass123!",
        )

        assert user.username == "valid-user_123"

    def test_email_format_username_accepted(self) -> None:
        user = UserCreate(
            email="test@example.com",
            username="user@company.com",
            name="Test User",
            role_id=uuid4(),
            password="SecurePass123!",
        )

        assert user.username == "user@company.com"

    def test_username_with_plus_accepted(self) -> None:
        user = UserCreate(
            email="test@example.com",
            username="user+tag@company.com",
            name="Test User",
            role_id=uuid4(),
            password="SecurePass123!",
        )

        assert user.username == "user+tag@company.com"

    def test_username_with_spaces_raises(self) -> None:
        with pytest.raises(ValidationError, match="Username must contain only"):
            UserCreate(
                email="test@example.com",
                username="user name",
                name="Test User",
                role_id=uuid4(),
                password="SecurePass123!",
            )

    def test_username_with_invalid_chars_raises(self) -> None:
        with pytest.raises(ValidationError, match="Username must contain only"):
            UserCreate(
                email="test@example.com",
                username="user$name",
                name="Test User",
                role_id=uuid4(),
                password="SecurePass123!",
            )


class TestUserInviteRequestUsernameValidation:
    """Tests for UserInviteRequest.validate_username."""

    def test_valid_username(self) -> None:
        invite = UserInviteRequest(
            email="test@example.com",
            username="valid-user_123",
            name="Test User",
            role_id=uuid4(),
        )

        assert invite.username == "valid-user_123"

    def test_email_format_username_accepted(self) -> None:
        invite = UserInviteRequest(
            email="test@example.com",
            username="user@company.com",
            name="Test User",
            role_id=uuid4(),
        )

        assert invite.username == "user@company.com"

    def test_username_with_spaces_raises(self) -> None:
        with pytest.raises(ValidationError, match="Username must contain only"):
            UserInviteRequest(
                email="test@example.com",
                username="user name",
                name="Test User",
                role_id=uuid4(),
            )


class TestUserResponseFacilityAccessCoercion:
    """Tests for UserResponse.facility_access string-to-UUID coercion."""

    def test_coerces_string_facility_ids_to_uuid(self) -> None:
        facility_id = uuid4()
        now = datetime.now(UTC)
        response = UserResponse(
            id=uuid4(),
            email="test@example.com",
            username="testuser",
            name="Test User",
            title=None,
            organization_id=uuid4(),
            role_id=uuid4(),
            facility_access=[str(facility_id)],
            has_all_facility_access=False,
            status="active",
            is_active=True,
            is_internal=False,
            authentication_provider="native",
            last_login_at=None,
            created_at=now,
            updated_at=now,
        )

        assert response.facility_access == [facility_id]
        assert isinstance(response.facility_access[0], UUID)

    def test_accepts_uuid_facility_ids_directly(self) -> None:
        facility_id = uuid4()
        now = datetime.now(UTC)
        response = UserResponse(
            id=uuid4(),
            email="test@example.com",
            username="testuser",
            name="Test User",
            title=None,
            organization_id=uuid4(),
            role_id=uuid4(),
            facility_access=[facility_id],
            has_all_facility_access=False,
            status="active",
            is_active=True,
            is_internal=False,
            authentication_provider="native",
            last_login_at=None,
            created_at=now,
            updated_at=now,
        )

        assert response.facility_access == [facility_id]

    def test_none_facility_access_stays_none(self) -> None:
        now = datetime.now(UTC)
        response = UserResponse(
            id=uuid4(),
            email="test@example.com",
            username="testuser",
            name="Test User",
            title=None,
            organization_id=uuid4(),
            role_id=uuid4(),
            facility_access=None,
            has_all_facility_access=False,
            status="active",
            is_active=True,
            is_internal=False,
            authentication_provider="native",
            last_login_at=None,
            created_at=now,
            updated_at=now,
        )

        assert response.facility_access is None
