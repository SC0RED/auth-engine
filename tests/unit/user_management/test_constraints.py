"""Tests for User Management Module constraint registrations."""

from collections.abc import Iterator
from http import HTTPStatus

import pytest

from src.core.exceptions.constraint_registry import (
    clear_registry,
    find_constraint,
    get_registered_constraints,
)
from src.user_management.constraints import register_all_constraints


@pytest.fixture(autouse=True)
def _fresh_constraints() -> Iterator[None]:
    """Re-register UMM constraints before each test.

    Other test modules may clear the global registry, so we rebuild it here
    to guarantee test isolation regardless of execution order.
    """
    clear_registry()
    register_all_constraints()
    yield
    clear_registry()


class TestConstraintRegistrations:
    """Tests verifying that all UMM constraints are registered."""

    def test_users_email_constraint(self) -> None:
        """uq_users_email maps to USER_EMAIL_EXISTS with 409."""
        result = find_constraint("uq_users_email")

        assert result.error_code == "USER_EMAIL_EXISTS"
        assert result.http_status == HTTPStatus.CONFLICT

    def test_users_username_constraint(self) -> None:
        """uq_users_username maps to USER_USERNAME_EXISTS with 409."""
        result = find_constraint("uq_users_username")

        assert result.error_code == "USER_USERNAME_EXISTS"
        assert result.http_status == HTTPStatus.CONFLICT

    def test_users_role_fk_constraint(self) -> None:
        """fk_users_role_id maps to USER_ROLE_MISMATCH with 400."""
        result = find_constraint("fk_users_role_id")

        assert result.error_code == "USER_ROLE_MISMATCH"
        assert result.http_status == HTTPStatus.BAD_REQUEST

    def test_users_organization_fk_constraint(self) -> None:
        """fk_users_organization_id maps to NOT_FOUND with 404."""
        result = find_constraint("fk_users_organization_id")

        assert result.error_code == "NOT_FOUND"
        assert result.http_status == HTTPStatus.NOT_FOUND

    def test_roles_name_org_constraint(self) -> None:
        """uq_roles_name_org maps to ROLE_NAME_EXISTS with 409."""
        result = find_constraint("uq_roles_name_org")

        assert result.error_code == "ROLE_NAME_EXISTS"
        assert result.http_status == HTTPStatus.CONFLICT

    def test_role_permissions_constraint(self) -> None:
        """uq_role_permissions_role_screen maps to CONFLICT with 409."""
        result = find_constraint("uq_role_permissions_role_screen")

        assert result.error_code == "CONFLICT"
        assert result.http_status == HTTPStatus.CONFLICT

    def test_org_relationships_constraint(self) -> None:
        """uq_org_relationships maps to CONFLICT with 409."""
        result = find_constraint("uq_org_relationships")

        assert result.error_code == "CONFLICT"
        assert result.http_status == HTTPStatus.CONFLICT

    def test_all_spec_constraints_registered(self) -> None:
        """All constraints from the spec are present in the registry."""
        registered = get_registered_constraints()

        expected_constraints = [
            "uq_users_email",
            "uq_users_username",
            "fk_users_role_id",
            "fk_users_organization_id",
            "uq_roles_name_org",
            "uq_role_permissions_role_screen",
            "uq_org_relationships",
        ]
        for constraint in expected_constraints:
            assert constraint in registered, f"Missing constraint: {constraint}"
