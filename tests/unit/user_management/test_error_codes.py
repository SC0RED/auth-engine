"""Tests for domain error code constants."""

from src.user_management import error_codes


class TestAuthErrorCodes:
    """Tests for authentication error code constants."""

    def test_auth_codes_are_strings(self) -> None:
        """All auth error codes must be plain strings."""
        auth_codes = [
            error_codes.AUTH_USER_DEACTIVATED,
            error_codes.AUTH_USER_INVITED,
            error_codes.AUTH_INVITATION_EXPIRED,
            error_codes.AUTH_INVITATION_INVALID,
            error_codes.AUTH_RESET_CODE_EXPIRED,
            error_codes.AUTH_RESET_CODE_INVALID,
            error_codes.AUTH_PASSWORD_WEAK,
            error_codes.AUTH_MFA_INVALID,
            error_codes.AUTH_SSO_NATIVE_ONLY,
            error_codes.AUTH_SSO_CODE_INVALID,
            error_codes.AUTH_SSO_DISABLED,
            error_codes.AUTH_ORG_SUSPENDED,
        ]
        for code in auth_codes:
            assert isinstance(code, str)
            assert code.startswith("AUTH_")

    def test_auth_code_count(self) -> None:
        """Module spec Section 14 defines 12 AUTH_ codes."""
        auth_constants = [
            name for name in dir(error_codes) if name.startswith("AUTH_") and name.isupper()
        ]
        assert len(auth_constants) == 12


class TestUserErrorCodes:
    """Tests for user error code constants."""

    def test_user_codes_are_strings(self) -> None:
        """All user error codes must be plain strings."""
        user_codes = [
            error_codes.USER_EMAIL_EXISTS,
            error_codes.USER_USERNAME_EXISTS,
            error_codes.USER_LAST_ADMIN,
            error_codes.USER_ROLE_MISMATCH,
            error_codes.USER_FACILITY_MISMATCH,
            error_codes.USER_NOT_INVITED,
        ]
        for code in user_codes:
            assert isinstance(code, str)
            assert code.startswith("USER_")

    def test_user_code_count(self) -> None:
        """Module spec Section 14 defines 6 USER_ codes."""
        user_constants = [
            name for name in dir(error_codes) if name.startswith("USER_") and name.isupper()
        ]
        assert len(user_constants) == 6


class TestRoleErrorCodes:
    """Tests for role error code constants."""

    def test_role_codes_are_strings(self) -> None:
        """All role error codes must be plain strings."""
        role_codes = [
            error_codes.ROLE_HAS_USERS,
            error_codes.ROLE_IS_SYSTEM,
            error_codes.ROLE_NAME_EXISTS,
        ]
        for code in role_codes:
            assert isinstance(code, str)
            assert code.startswith("ROLE_")

    def test_role_code_count(self) -> None:
        """Module spec Section 14 defines 3 ROLE_ codes."""
        role_constants = [
            name for name in dir(error_codes) if name.startswith("ROLE_") and name.isupper()
        ]
        assert len(role_constants) == 3


class TestOrgErrorCodes:
    """Tests for organization error code constants."""

    def test_org_codes_are_strings(self) -> None:
        """All org error codes must be plain strings."""
        org_codes = [
            error_codes.ORG_HAS_ACTIVE_CHILDREN,
            error_codes.ORG_CONTRACT_EXPIRED,
        ]
        for code in org_codes:
            assert isinstance(code, str)
            assert code.startswith("ORG_")

    def test_org_code_count(self) -> None:
        """ORG_ codes: HAS_ACTIVE_CHILDREN, CONTRACT_EXPIRED, INVALID_STATUS_TRANSITION, etc."""
        org_constants = [
            name for name in dir(error_codes) if name.startswith("ORG_") and name.isupper()
        ]
        assert len(org_constants) == 4


class TestAllDomainErrorCodes:
    """Cross-cutting tests for all domain error codes."""

    def test_no_duplicate_code_values(self) -> None:
        """All code values across all domains must be unique."""
        all_codes = [
            value
            for name in dir(error_codes)
            if not name.startswith("_") and name.isupper()
            for value in [getattr(error_codes, name)]
            if isinstance(value, str)
        ]
        assert len(all_codes) == len(set(all_codes))

    def test_total_domain_code_count(self) -> None:
        """Total domain error codes: 23 original + 4 new (ORG + FACILITY)."""
        all_constants = [
            name for name in dir(error_codes) if not name.startswith("_") and name.isupper()
        ]
        assert len(all_constants) == 27

    def test_code_values_match_names(self) -> None:
        """Each constant's value must equal its attribute name."""
        for name in dir(error_codes):
            if name.startswith("_") or not name.isupper():
                continue
            value = getattr(error_codes, name)
            if isinstance(value, str):
                assert value == name
