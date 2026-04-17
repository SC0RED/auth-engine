"""Tests for the constraint registry."""

from collections.abc import Iterator
from http import HTTPStatus

import pytest

from src.core.exceptions.constraint_registry import (
    ConstraintMapping,
    clear_registry,
    find_constraint,
    get_registered_constraints,
    register_constraint,
)


@pytest.fixture(autouse=True)
def _clean_registry() -> Iterator[None]:
    """Clear the constraint registry before and after each test."""
    clear_registry()
    yield
    clear_registry()


class TestConstraintMapping:
    """Tests for the ConstraintMapping dataclass."""

    def test_create_mapping(self) -> None:
        """ConstraintMapping stores error_code, http_status, and message."""
        mapping = ConstraintMapping(
            error_code="USER_EMAIL_EXISTS",
            http_status=HTTPStatus.CONFLICT,
            message="Email already registered",
        )

        assert mapping.error_code == "USER_EMAIL_EXISTS"
        assert mapping.http_status == HTTPStatus.CONFLICT
        assert mapping.message == "Email already registered"

    def test_mapping_is_frozen(self) -> None:
        """ConstraintMapping instances are immutable."""
        mapping = ConstraintMapping(
            error_code="CONFLICT",
            http_status=HTTPStatus.CONFLICT,
            message="Conflict",
        )

        with pytest.raises(AttributeError):
            mapping.error_code = "OTHER"


class TestRegisterConstraint:
    """Tests for the register_constraint function."""

    def test_register_single_constraint(self) -> None:
        """Registering a constraint adds it to the registry."""
        register_constraint(
            constraint_name="uq_users_email",
            error_code="USER_EMAIL_EXISTS",
            http_status=HTTPStatus.CONFLICT,
            message="Email already registered",
        )

        result = find_constraint("uq_users_email")
        assert result.error_code == "USER_EMAIL_EXISTS"
        assert result.http_status == HTTPStatus.CONFLICT
        assert result.message == "Email already registered"

    def test_register_multiple_constraints(self) -> None:
        """Multiple constraints can be registered independently."""
        register_constraint(
            "uq_users_email", "USER_EMAIL_EXISTS", HTTPStatus.CONFLICT, "Email taken"
        )
        register_constraint(
            "uq_users_username", "USER_USERNAME_EXISTS", HTTPStatus.CONFLICT, "Username taken"
        )

        assert find_constraint("uq_users_email").error_code == "USER_EMAIL_EXISTS"
        assert find_constraint("uq_users_username").error_code == "USER_USERNAME_EXISTS"

    def test_register_duplicate_raises_value_error(self) -> None:
        """Registering the same constraint name twice raises ValueError."""
        register_constraint(
            "uq_users_email", "USER_EMAIL_EXISTS", HTTPStatus.CONFLICT, "Email taken"
        )

        with pytest.raises(ValueError, match="already registered"):
            register_constraint("uq_users_email", "OTHER_CODE", HTTPStatus.BAD_REQUEST, "Other")


class TestLookupConstraint:
    """Tests for the find_constraint function."""

    def test_lookup_registered_constraint(self) -> None:
        """Looking up a registered constraint returns the mapping."""
        register_constraint(
            "fk_users_role_id", "USER_ROLE_MISMATCH", HTTPStatus.BAD_REQUEST, "Bad role"
        )

        result = find_constraint("fk_users_role_id")

        assert result.error_code == "USER_ROLE_MISMATCH"
        assert result.http_status == HTTPStatus.BAD_REQUEST

    def test_lookup_unregistered_returns_default(self) -> None:
        """Looking up an unknown constraint returns the default CONFLICT mapping."""
        result = find_constraint("unknown_constraint")

        assert result.error_code == "CONFLICT"
        assert result.http_status == HTTPStatus.CONFLICT
        assert result.message == "A conflicting record already exists"

    def test_lookup_empty_string_returns_default(self) -> None:
        """Looking up an empty string returns the default."""
        result = find_constraint("")

        assert result.error_code == "CONFLICT"
        assert result.http_status == HTTPStatus.CONFLICT


class TestClearRegistry:
    """Tests for the clear_registry function."""

    def test_clear_removes_all_entries(self) -> None:
        """Clearing the registry removes all registered constraints."""
        register_constraint("uq_test", "TEST_CODE", HTTPStatus.CONFLICT, "Test")
        assert get_registered_constraints()

        clear_registry()

        assert get_registered_constraints() == {}

    def test_lookup_after_clear_returns_default(self) -> None:
        """After clearing, lookups return the default mapping."""
        register_constraint("uq_test", "TEST_CODE", HTTPStatus.CONFLICT, "Test")
        clear_registry()

        result = find_constraint("uq_test")
        assert result.error_code == "CONFLICT"


class TestGetRegisteredConstraints:
    """Tests for the get_registered_constraints function."""

    def test_returns_copy(self) -> None:
        """The returned dict is a copy, not a reference to the internal registry."""
        register_constraint("uq_test", "TEST_CODE", HTTPStatus.CONFLICT, "Test")

        constraints = get_registered_constraints()
        constraints.clear()

        assert get_registered_constraints() != {}

    def test_returns_all_registered(self) -> None:
        """All registered constraints are included in the result."""
        register_constraint("uq_a", "CODE_A", HTTPStatus.CONFLICT, "A")
        register_constraint("uq_b", "CODE_B", HTTPStatus.BAD_REQUEST, "B")

        constraints = get_registered_constraints()

        assert len(constraints) == 2
        assert "uq_a" in constraints
        assert "uq_b" in constraints
