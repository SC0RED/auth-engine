"""Constraint registry for mapping PostgreSQL constraint violations to domain error codes.

Maps database constraint names (e.g., ``uq_users_email``) to domain error codes
(e.g., ``USER_EMAIL_EXISTS``), HTTP status codes, and human-readable messages.

New modules register their constraint mappings by calling
``register_constraint()`` at module import time.

Reference: Platform spec Section 7.3.
"""

from dataclasses import dataclass
from http import HTTPStatus


@dataclass(frozen=True)
class ConstraintMapping:
    """Immutable mapping from a database constraint to a domain error response.

    Attributes:
        error_code: Domain error code string (e.g., ``USER_EMAIL_EXISTS``).
        http_status: HTTP status code for the response.
        message: Human-readable error message returned to the client.
    """

    error_code: str
    http_status: int
    message: str


_registry: dict[str, ConstraintMapping] = {}

_DEFAULT_MAPPING = ConstraintMapping(
    error_code="CONFLICT",
    http_status=HTTPStatus.CONFLICT,
    message="A conflicting record already exists",
)


def register_constraint(
    constraint_name: str,
    error_code: str,
    http_status: int,
    message: str,
) -> None:
    """Register a database constraint-to-error-code mapping.

    Args:
        constraint_name: PostgreSQL constraint name (e.g., ``uq_users_email``).
        error_code: Domain error code (e.g., ``USER_EMAIL_EXISTS``).
        http_status: HTTP status code for the error response.
        message: Human-readable message for the client.

    Raises:
        ValueError: If the constraint name is already registered.
    """
    if constraint_name in _registry:
        existing = _registry[constraint_name]
        raise ValueError(
            f"Constraint '{constraint_name}' is already registered "
            f"with error code '{existing.error_code}'"
        )
    _registry[constraint_name] = ConstraintMapping(
        error_code=error_code,
        http_status=http_status,
        message=message,
    )


def find_constraint(constraint_name: str) -> ConstraintMapping:
    """Find the error mapping for a database constraint.

    Args:
        constraint_name: PostgreSQL constraint name.

    Returns:
        The registered mapping, or the default CONFLICT mapping if
        the constraint is not in the registry.
    """
    return _registry.get(constraint_name, _DEFAULT_MAPPING)


def clear_registry() -> None:
    """Remove all registered constraints. Used in tests only."""
    _registry.clear()


def get_registered_constraints() -> dict[str, ConstraintMapping]:
    """Return a copy of all registered constraints.

    Returns:
        Dictionary mapping constraint names to their mappings.
    """
    return dict(_registry)
