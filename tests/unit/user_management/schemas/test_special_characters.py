"""Tests for special character handling across all user management schemas.

Verifies that restricted fields (username, email) reject special characters
while free-text fields (names, descriptions, addresses, passwords) accept them
and preserve values unchanged.
"""

from __future__ import annotations

from typing import Any
from uuid import uuid4

import pytest
from pydantic import ValidationError

from src.user_management.schemas.auth import (
    LoginRequest,
    MfaSetupRequest,
    PasswordChangeRequest,
    SsoInitiateRequest,
)
from src.user_management.schemas.facility import FacilityCreate
from src.user_management.schemas.onboarding import OnboardingRequest
from src.user_management.schemas.organization import (
    OrganizationCreate,
    OrganizationStatusUpdate,
)
from src.user_management.schemas.role import RoleCreate, RolePermissionPayload
from src.user_management.schemas.user import UserCreate, UserInviteRequest

# ---------------------------------------------------------------------------
# Special character test values
# ---------------------------------------------------------------------------

SPECIAL_CHARACTERS: list[tuple[str, str]] = [
    ("html_script_tag", "<script>alert('xss')</script>"),
    ("html_img_tag", "<img src=x onerror=alert(1)>"),
    ("sql_injection_drop", "'; DROP TABLE users; --"),
    ("sql_injection_boolean", "1 OR 1=1"),
    ("unicode_emoji", "\U0001f3e5"),
    ("unicode_rtl_arabic", "\u0645\u0633\u062a\u0634\u0641\u0649"),
    ("unicode_zero_width_space", "test\u200bvalue"),
    ("unicode_combining_mark", "O\u0308rganization"),
    ("quote_apostrophe", "O'Brien"),
    ("quote_double", 'She said "hello"'),
    ("backslash_escape", "test\\value"),
    ("control_char_newline", "line1\nline2"),
    ("control_char_tab", "col1\tcol2"),
    ("control_char_null_byte", "test\x00value"),
    ("path_traversal", "../../etc/passwd"),
]

# IDs for parametrize readability
_SPECIAL_CHAR_IDS = [pair[0] for pair in SPECIAL_CHARACTERS]

# ---------------------------------------------------------------------------
# Builder helpers — return valid kwargs with optional overrides
# ---------------------------------------------------------------------------

_ROLE_ID = uuid4()
_ORG_TYPE_ID = uuid4()
_ORG_ID = uuid4()


def _build_user_create_kwargs(**overrides: Any) -> dict[str, Any]:
    defaults: dict[str, Any] = {
        "email": "test@example.com",
        "username": "validuser",
        "name": "Test User",
        "role_id": _ROLE_ID,
        "password": "SecurePass123!",
    }
    defaults.update(overrides)
    return defaults


def _build_organization_create_kwargs(**overrides: Any) -> dict[str, Any]:
    defaults: dict[str, Any] = {
        "name": "Test Org",
        "organization_type_id": _ORG_TYPE_ID,
        "tenant_type": "hospital",
        "subscription_tier": "enterprise",
        "primary_contact_email": "admin@example.com",
    }
    defaults.update(overrides)
    return defaults


def _build_facility_create_kwargs(**overrides: Any) -> dict[str, Any]:
    defaults: dict[str, Any] = {
        "name": "Test Facility",
        "organization_id": _ORG_ID,
        "facility_type": "hospital",
        "address_line_1": "123 Main St",
        "city": "Springfield",
        "state_province": "IL",
        "postal_code": "62704",
    }
    defaults.update(overrides)
    return defaults


def _build_onboarding_request_kwargs(**overrides: Any) -> dict[str, Any]:
    defaults: dict[str, Any] = {
        "organization_name": "Test Org",
        "organization_type_id": _ORG_TYPE_ID,
        "tenant_type": "hospital",
        "subscription_tier": "enterprise",
        "facility_name": "Test Facility",
        "facility_type": "hospital",
        "address_line_1": "123 Main St",
        "city": "Springfield",
        "state_province": "IL",
        "postal_code": "62704",
        "admin_email": "admin@example.com",
        "admin_name": "Admin User",
        "admin_username": "adminuser",
    }
    defaults.update(overrides)
    return defaults


# ===================================================================
# UserCreate
# ===================================================================


class TestUserCreateSpecialCharacters:
    """UserCreate: username rejects special chars, free-text fields accept."""

    @pytest.mark.parametrize(
        ("char_id", "value"),
        SPECIAL_CHARACTERS,
        ids=_SPECIAL_CHAR_IDS,
    )
    def test_username_rejects_special_characters(
        self,
        char_id: str,
        value: str,
    ) -> None:
        with pytest.raises(ValidationError):
            UserCreate(**_build_user_create_kwargs(username=value))

    @pytest.mark.parametrize(
        ("char_id", "value"),
        SPECIAL_CHARACTERS,
        ids=_SPECIAL_CHAR_IDS,
    )
    def test_name_accepts_special_characters(
        self,
        char_id: str,
        value: str,
    ) -> None:
        result = UserCreate(**_build_user_create_kwargs(name=value))
        assert result.name == value

    @pytest.mark.parametrize(
        ("char_id", "value"),
        SPECIAL_CHARACTERS,
        ids=_SPECIAL_CHAR_IDS,
    )
    def test_title_accepts_special_characters(
        self,
        char_id: str,
        value: str,
    ) -> None:
        result = UserCreate(**_build_user_create_kwargs(title=value))
        assert result.title == value

    @pytest.mark.parametrize(
        ("char_id", "value"),
        SPECIAL_CHARACTERS,
        ids=_SPECIAL_CHAR_IDS,
    )
    def test_password_accepts_special_characters(
        self,
        char_id: str,
        value: str,
    ) -> None:
        # Password min_length is 8; pad short values
        password = value if len(value) >= 8 else value + "X" * (8 - len(value))
        result = UserCreate(**_build_user_create_kwargs(password=password))
        assert result.password == password


# ===================================================================
# UserInviteRequest
# ===================================================================


class TestUserInviteSpecialCharacters:
    """UserInviteRequest: username rejects, name accepts."""

    @pytest.mark.parametrize(
        ("char_id", "value"),
        SPECIAL_CHARACTERS,
        ids=_SPECIAL_CHAR_IDS,
    )
    def test_username_rejects_special_characters(
        self,
        char_id: str,
        value: str,
    ) -> None:
        kwargs: dict[str, Any] = {
            "email": "test@example.com",
            "username": value,
            "name": "Test User",
            "role_id": _ROLE_ID,
        }
        with pytest.raises(ValidationError):
            UserInviteRequest(**kwargs)

    @pytest.mark.parametrize(
        ("char_id", "value"),
        SPECIAL_CHARACTERS,
        ids=_SPECIAL_CHAR_IDS,
    )
    def test_name_accepts_special_characters(
        self,
        char_id: str,
        value: str,
    ) -> None:
        kwargs: dict[str, Any] = {
            "email": "test@example.com",
            "username": "validuser",
            "name": value,
            "role_id": _ROLE_ID,
        }
        result = UserInviteRequest(**kwargs)
        assert result.name == value


# ===================================================================
# OrganizationCreate / OrganizationStatusUpdate
# ===================================================================


class TestOrganizationSchemaSpecialCharacters:
    """Organization schemas: all text fields accept special characters."""

    @pytest.mark.parametrize(
        ("char_id", "value"),
        SPECIAL_CHARACTERS,
        ids=_SPECIAL_CHAR_IDS,
    )
    def test_name_accepts_special_characters(
        self,
        char_id: str,
        value: str,
    ) -> None:
        result = OrganizationCreate(
            **_build_organization_create_kwargs(name=value),
        )
        assert result.name == value

    @pytest.mark.parametrize(
        ("char_id", "value"),
        SPECIAL_CHARACTERS,
        ids=_SPECIAL_CHAR_IDS,
    )
    def test_primary_contact_email_accepts_special_characters(
        self,
        char_id: str,
        value: str,
    ) -> None:
        """primary_contact_email is plain str, not EmailStr — accepts anything."""
        result = OrganizationCreate(
            **_build_organization_create_kwargs(primary_contact_email=value),
        )
        assert result.primary_contact_email == value

    @pytest.mark.parametrize(
        ("char_id", "value"),
        SPECIAL_CHARACTERS,
        ids=_SPECIAL_CHAR_IDS,
    )
    def test_settings_values_accept_special_characters(
        self,
        char_id: str,
        value: str,
    ) -> None:
        result = OrganizationCreate(
            **_build_organization_create_kwargs(settings={"key": value}),
        )
        assert result.settings == {"key": value}

    @pytest.mark.parametrize(
        ("char_id", "value"),
        SPECIAL_CHARACTERS,
        ids=_SPECIAL_CHAR_IDS,
    )
    def test_status_update_accepts_special_characters(
        self,
        char_id: str,
        value: str,
    ) -> None:
        result = OrganizationStatusUpdate(status=value)
        assert result.status == value


# ===================================================================
# FacilityCreate
# ===================================================================


class TestFacilityCreateSpecialCharacters:
    """FacilityCreate: all text fields accept special characters."""

    @pytest.mark.parametrize(
        ("char_id", "value"),
        SPECIAL_CHARACTERS,
        ids=_SPECIAL_CHAR_IDS,
    )
    def test_name_accepts_special_characters(
        self,
        char_id: str,
        value: str,
    ) -> None:
        result = FacilityCreate(**_build_facility_create_kwargs(name=value))
        assert result.name == value

    @pytest.mark.parametrize(
        ("char_id", "value"),
        SPECIAL_CHARACTERS,
        ids=_SPECIAL_CHAR_IDS,
    )
    def test_address_accepts_special_characters(
        self,
        char_id: str,
        value: str,
    ) -> None:
        result = FacilityCreate(
            **_build_facility_create_kwargs(address_line_1=value),
        )
        assert result.address_line_1 == value

    @pytest.mark.parametrize(
        ("char_id", "value"),
        SPECIAL_CHARACTERS,
        ids=_SPECIAL_CHAR_IDS,
    )
    def test_city_accepts_special_characters(
        self,
        char_id: str,
        value: str,
    ) -> None:
        result = FacilityCreate(**_build_facility_create_kwargs(city=value))
        assert result.city == value

    @pytest.mark.parametrize(
        ("char_id", "value"),
        SPECIAL_CHARACTERS,
        ids=_SPECIAL_CHAR_IDS,
    )
    def test_attributes_accept_special_characters(
        self,
        char_id: str,
        value: str,
    ) -> None:
        result = FacilityCreate(
            **_build_facility_create_kwargs(attributes={"key": value}),
        )
        assert result.attributes == {"key": value}


# ===================================================================
# RoleCreate / RolePermissionPayload
# ===================================================================


class TestRoleSchemaSpecialCharacters:
    """Role schemas: name, description, screen_code accept special chars."""

    @pytest.mark.parametrize(
        ("char_id", "value"),
        SPECIAL_CHARACTERS,
        ids=_SPECIAL_CHAR_IDS,
    )
    def test_role_name_accepts_special_characters(
        self,
        char_id: str,
        value: str,
    ) -> None:
        result = RoleCreate(name=value, description=None)
        assert result.name == value

    @pytest.mark.parametrize(
        ("char_id", "value"),
        SPECIAL_CHARACTERS,
        ids=_SPECIAL_CHAR_IDS,
    )
    def test_role_description_accepts_special_characters(
        self,
        char_id: str,
        value: str,
    ) -> None:
        result = RoleCreate(name="Valid Role", description=value)
        assert result.description == value

    @pytest.mark.parametrize(
        ("char_id", "value"),
        SPECIAL_CHARACTERS,
        ids=_SPECIAL_CHAR_IDS,
    )
    def test_screen_code_accepts_special_characters(
        self,
        char_id: str,
        value: str,
    ) -> None:
        result = RolePermissionPayload(screen_code=value)
        assert result.screen_code == value


# ===================================================================
# OnboardingRequest
# ===================================================================


class TestOnboardingRequestSpecialCharacters:
    """OnboardingRequest: admin_email rejects, text fields accept."""

    @pytest.mark.parametrize(
        ("char_id", "value"),
        SPECIAL_CHARACTERS,
        ids=_SPECIAL_CHAR_IDS,
    )
    def test_admin_email_rejects_special_characters(
        self,
        char_id: str,
        value: str,
    ) -> None:
        with pytest.raises(ValidationError):
            OnboardingRequest(
                **_build_onboarding_request_kwargs(admin_email=value),
            )

    @pytest.mark.parametrize(
        ("char_id", "value"),
        SPECIAL_CHARACTERS,
        ids=_SPECIAL_CHAR_IDS,
    )
    def test_admin_username_accepts_special_characters(
        self,
        char_id: str,
        value: str,
    ) -> None:
        """admin_username has no regex validator — accepts all strings."""
        result = OnboardingRequest(
            **_build_onboarding_request_kwargs(admin_username=value),
        )
        assert result.admin_username == value

    @pytest.mark.parametrize(
        ("char_id", "value"),
        SPECIAL_CHARACTERS,
        ids=_SPECIAL_CHAR_IDS,
    )
    def test_admin_name_accepts_special_characters(
        self,
        char_id: str,
        value: str,
    ) -> None:
        result = OnboardingRequest(
            **_build_onboarding_request_kwargs(admin_name=value),
        )
        assert result.admin_name == value

    @pytest.mark.parametrize(
        ("char_id", "value"),
        SPECIAL_CHARACTERS,
        ids=_SPECIAL_CHAR_IDS,
    )
    def test_organization_name_accepts_special_characters(
        self,
        char_id: str,
        value: str,
    ) -> None:
        result = OnboardingRequest(
            **_build_onboarding_request_kwargs(organization_name=value),
        )
        assert result.organization_name == value

    @pytest.mark.parametrize(
        ("char_id", "value"),
        SPECIAL_CHARACTERS,
        ids=_SPECIAL_CHAR_IDS,
    )
    def test_facility_name_accepts_special_characters(
        self,
        char_id: str,
        value: str,
    ) -> None:
        result = OnboardingRequest(
            **_build_onboarding_request_kwargs(facility_name=value),
        )
        assert result.facility_name == value


# ===================================================================
# Auth schemas
# ===================================================================


class TestAuthSchemaSpecialCharacters:
    """Auth schemas: no character restrictions on any fields."""

    @pytest.mark.parametrize(
        ("char_id", "value"),
        SPECIAL_CHARACTERS,
        ids=_SPECIAL_CHAR_IDS,
    )
    def test_login_username_accepts_special_characters(
        self,
        char_id: str,
        value: str,
    ) -> None:
        result = LoginRequest(username=value, password="anything")
        assert result.username == value

    @pytest.mark.parametrize(
        ("char_id", "value"),
        SPECIAL_CHARACTERS,
        ids=_SPECIAL_CHAR_IDS,
    )
    def test_login_password_accepts_special_characters(
        self,
        char_id: str,
        value: str,
    ) -> None:
        result = LoginRequest(username="user", password=value)
        assert result.password == value

    @pytest.mark.parametrize(
        ("char_id", "value"),
        SPECIAL_CHARACTERS,
        ids=_SPECIAL_CHAR_IDS,
    )
    def test_password_change_accepts_special_characters(
        self,
        char_id: str,
        value: str,
    ) -> None:
        new_pw = value if len(value) >= 8 else value + "X" * (8 - len(value))
        result = PasswordChangeRequest(
            current_password=value,
            new_password=new_pw,
        )
        assert result.current_password == value
        assert result.new_password == new_pw

    @pytest.mark.parametrize(
        ("char_id", "value"),
        SPECIAL_CHARACTERS,
        ids=_SPECIAL_CHAR_IDS,
    )
    def test_mfa_setup_accepts_special_characters(
        self,
        char_id: str,
        value: str,
    ) -> None:
        result = MfaSetupRequest(
            mfa_type=value,
            current_password=value,
            phone_number=value,
        )
        assert result.mfa_type == value
        assert result.current_password == value
        assert result.phone_number == value

    @pytest.mark.parametrize(
        ("char_id", "value"),
        SPECIAL_CHARACTERS,
        ids=_SPECIAL_CHAR_IDS,
    )
    def test_sso_initiate_accepts_special_characters(
        self,
        char_id: str,
        value: str,
    ) -> None:
        result = SsoInitiateRequest(provider=value)
        assert result.provider == value


# ===================================================================
# Whitespace-only inputs
# ===================================================================


class TestWhitespaceOnlyInputs:
    """Document current behavior: whitespace-only strings vs min_length."""

    def test_user_create_name_accepts_whitespace_only(self) -> None:
        """Pydantic does NOT strip whitespace — ' ' satisfies min_length=1."""
        result = UserCreate(**_build_user_create_kwargs(name=" "))
        assert result.name == " "

    def test_user_create_username_rejects_whitespace_only(self) -> None:
        """Username regex ^[a-zA-Z0-9_.@+-]+$ rejects spaces."""
        with pytest.raises(ValidationError):
            UserCreate(**_build_user_create_kwargs(username="   "))

    def test_user_invite_name_accepts_whitespace_only(self) -> None:
        kwargs: dict[str, Any] = {
            "email": "test@example.com",
            "username": "validuser",
            "name": " ",
            "role_id": _ROLE_ID,
        }
        result = UserInviteRequest(**kwargs)
        assert result.name == " "

    def test_user_invite_username_rejects_whitespace_only(self) -> None:
        kwargs: dict[str, Any] = {
            "email": "test@example.com",
            "username": "   ",
            "name": "Test",
            "role_id": _ROLE_ID,
        }
        with pytest.raises(ValidationError):
            UserInviteRequest(**kwargs)

    def test_organization_name_accepts_whitespace_only(self) -> None:
        result = OrganizationCreate(
            **_build_organization_create_kwargs(name=" "),
        )
        assert result.name == " "

    def test_facility_name_accepts_whitespace_only(self) -> None:
        result = FacilityCreate(**_build_facility_create_kwargs(name=" "))
        assert result.name == " "

    def test_role_name_accepts_whitespace_only(self) -> None:
        result = RoleCreate(name=" ", description=None)
        assert result.name == " "

    def test_onboarding_admin_name_accepts_whitespace_only(self) -> None:
        result = OnboardingRequest(
            **_build_onboarding_request_kwargs(admin_name=" "),
        )
        assert result.admin_name == " "

    def test_onboarding_admin_email_rejects_whitespace_only(self) -> None:
        """EmailStr rejects whitespace-only strings."""
        with pytest.raises(ValidationError):
            OnboardingRequest(
                **_build_onboarding_request_kwargs(admin_email="   "),
            )

    def test_login_username_accepts_whitespace_only(self) -> None:
        result = LoginRequest(username=" ", password="x")
        assert result.username == " "

    def test_status_update_accepts_whitespace_only(self) -> None:
        result = OrganizationStatusUpdate(status=" ")
        assert result.status == " "
