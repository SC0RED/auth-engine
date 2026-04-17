"""Tests for authentication models."""

from src.auth.models import UserClaims


class TestUserClaims:
    """Tests for UserClaims model."""

    def test_create_with_all_fields(self) -> None:
        """Test creating UserClaims with all fields."""
        claims = UserClaims(
            sub="abc-123-def",
            email="user@example.com",
            email_verified=True,
            cognito_username="testuser",
        )

        assert claims.sub == "abc-123-def"
        assert claims.email == "user@example.com"
        assert claims.email_verified is True
        assert claims.cognito_username == "testuser"

    def test_create_with_defaults(self) -> None:
        """Test creating UserClaims with minimal fields."""
        claims = UserClaims(sub="abc-123")

        assert claims.sub == "abc-123"
        assert claims.email == ""
        assert claims.email_verified is False
        assert claims.cognito_username == ""

    def test_sub_is_required(self) -> None:
        """Test that sub field is required."""
        claims = UserClaims(sub="required-sub")
        assert claims.sub == "required-sub"
