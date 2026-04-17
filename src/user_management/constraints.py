"""Database constraint registrations for the User Management Module.

Maps PostgreSQL constraint names to domain error codes so that
``IntegrityError`` exceptions are translated into meaningful API responses.

Reference: Platform spec Section 7.3, Module spec Section 2.2.
"""

from http import HTTPStatus

from src.core.exceptions.constraint_registry import register_constraint
from src.user_management import error_codes


def register_all_constraints() -> None:
    """Register all UMM database constraints in the constraint registry.

    Called at module import time. Can also be called explicitly in tests
    after ``clear_registry()`` to restore the constraint mappings.
    """
    # --- Users table ---

    register_constraint(
        constraint_name="uq_users_email",
        error_code=error_codes.USER_EMAIL_EXISTS,
        http_status=HTTPStatus.CONFLICT,
        message="Email address is already registered",
    )

    register_constraint(
        constraint_name="uq_users_username",
        error_code=error_codes.USER_USERNAME_EXISTS,
        http_status=HTTPStatus.CONFLICT,
        message="Username is already taken",
    )

    register_constraint(
        constraint_name="fk_users_role_id",
        error_code=error_codes.USER_ROLE_MISMATCH,
        http_status=HTTPStatus.BAD_REQUEST,
        message="Referenced role does not exist",
    )

    register_constraint(
        constraint_name="fk_users_organization_id",
        error_code="NOT_FOUND",
        http_status=HTTPStatus.NOT_FOUND,
        message="Referenced organization does not exist",
    )

    # --- Roles table ---

    register_constraint(
        constraint_name="uq_roles_name_org",
        error_code=error_codes.ROLE_NAME_EXISTS,
        http_status=HTTPStatus.CONFLICT,
        message="Role name already exists in this organization",
    )

    # --- Role permissions table ---

    register_constraint(
        constraint_name="uq_role_permissions_role_screen",
        error_code="CONFLICT",
        http_status=HTTPStatus.CONFLICT,
        message="Permission for this screen is already assigned to the role",
    )

    # --- Organization relationships table ---

    register_constraint(
        constraint_name="uq_org_relationships",
        error_code="CONFLICT",
        http_status=HTTPStatus.CONFLICT,
        message="This organization relationship already exists",
    )

    # --- Organizations table ---

    register_constraint(
        constraint_name="fk_organizations_organization_type_id",
        error_code="NOT_FOUND",
        http_status=HTTPStatus.NOT_FOUND,
        message="Referenced organization type does not exist",
    )

    register_constraint(
        constraint_name="fk_organizations_parent_id",
        error_code="NOT_FOUND",
        http_status=HTTPStatus.NOT_FOUND,
        message="Referenced parent organization does not exist",
    )

    # --- Facilities table ---

    register_constraint(
        constraint_name="fk_facilities_organization_id",
        error_code="NOT_FOUND",
        http_status=HTTPStatus.NOT_FOUND,
        message="Referenced organization does not exist",
    )


register_all_constraints()
