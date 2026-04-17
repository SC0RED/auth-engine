"""Tests for global error code constants."""

from src.core import error_codes


class TestGlobalErrorCodes:
    """Tests for global error code string constants."""

    def test_all_global_codes_are_strings(self) -> None:
        """Every exported constant must be a plain string."""
        codes = [
            error_codes.VALIDATION_ERROR,
            error_codes.INVALID_CREDENTIALS,
            error_codes.TOKEN_EXPIRED,
            error_codes.ACCOUNT_LOCKED,
            error_codes.FORCE_PASSWORD_CHANGE,
            error_codes.MFA_REQUIRED,
            error_codes.SSO_REQUIRED,
            error_codes.FORBIDDEN,
            error_codes.NOT_FOUND,
            error_codes.CONFLICT,
            error_codes.RATE_LIMITED,
            error_codes.INTERNAL_ERROR,
        ]
        for code in codes:
            assert isinstance(code, str)

    def test_global_code_count(self) -> None:
        """Platform spec Section 6.2 defines exactly 12 global error codes."""
        public_constants = [
            name for name in dir(error_codes) if not name.startswith("_") and name.isupper()
        ]
        assert len(public_constants) == 12

    def test_code_values_match_names(self) -> None:
        """Each constant's value must equal its attribute name."""
        assert error_codes.VALIDATION_ERROR == "VALIDATION_ERROR"
        assert error_codes.INVALID_CREDENTIALS == "INVALID_CREDENTIALS"
        assert error_codes.TOKEN_EXPIRED == "TOKEN_EXPIRED"
        assert error_codes.ACCOUNT_LOCKED == "ACCOUNT_LOCKED"
        assert error_codes.FORCE_PASSWORD_CHANGE == "FORCE_PASSWORD_CHANGE"
        assert error_codes.MFA_REQUIRED == "MFA_REQUIRED"
        assert error_codes.SSO_REQUIRED == "SSO_REQUIRED"
        assert error_codes.FORBIDDEN == "FORBIDDEN"
        assert error_codes.NOT_FOUND == "NOT_FOUND"
        assert error_codes.CONFLICT == "CONFLICT"
        assert error_codes.RATE_LIMITED == "RATE_LIMITED"
        assert error_codes.INTERNAL_ERROR == "INTERNAL_ERROR"

    def test_no_duplicate_code_values(self) -> None:
        """All code values must be unique."""
        codes = [
            error_codes.VALIDATION_ERROR,
            error_codes.INVALID_CREDENTIALS,
            error_codes.TOKEN_EXPIRED,
            error_codes.ACCOUNT_LOCKED,
            error_codes.FORCE_PASSWORD_CHANGE,
            error_codes.MFA_REQUIRED,
            error_codes.SSO_REQUIRED,
            error_codes.FORBIDDEN,
            error_codes.NOT_FOUND,
            error_codes.CONFLICT,
            error_codes.RATE_LIMITED,
            error_codes.INTERNAL_ERROR,
        ]
        assert len(codes) == len(set(codes))
