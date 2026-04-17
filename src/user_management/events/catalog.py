"""Event catalog with TypedDict payload definitions.

This module defines all domain events published by the user management module.
Each event has a corresponding TypedDict that defines its payload structure for
type-safe event publishing and handling.

Events are organized by domain:
- Tenant Events (6): Organization lifecycle events
- User Events (4): User account events
- Role Events (2): Role and permission events
- Facility Events (3): Facility management events
- Auth Events (5): Authentication and session events

Usage:
    from src.user_management.events.catalog import TENANT_CREATED, TenantCreatedPayload
    from src.core.events.publisher import publish_event

    publish_event(
        TENANT_CREATED,
        TenantCreatedPayload(
            organization_id=org.id,
            organization_name=org.name,
            ...
        ),
    )
"""

from datetime import datetime
from typing import TypedDict

# =============================================================================
# Event Name Constants
# =============================================================================

# Tenant Events (6)
TENANT_CREATED = "TenantCreated"
TENANT_ONBOARDED = "TenantOnboarded"
TENANT_UPDATED = "TenantUpdated"
TENANT_SUSPENDED = "TenantSuspended"
TENANT_CHURNED = "TenantChurned"
TENANT_REACTIVATED = "TenantReactivated"

# User Events (6)
USER_CREATED = "UserCreated"
USER_INVITED = "UserInvited"
USER_DEACTIVATED = "UserDeactivated"
USER_UPDATED = "UserUpdated"
USER_ROLE_ASSIGNED = "UserRoleAssigned"
USER_FACILITY_UPDATED = "UserFacilityUpdated"

# Role Events (3)
ROLE_CREATED = "RoleCreated"
ROLE_UPDATED = "RoleUpdated"
ROLE_DEACTIVATED = "RoleDeactivated"

# Facility Events (3)
FACILITY_CREATED = "FacilityCreated"
FACILITY_UPDATED = "FacilityUpdated"
FACILITY_DEACTIVATED = "FacilityDeactivated"

# Auth Events (5)
LOGIN_SUCCESS = "LoginSuccess"
LOGIN_FAILED = "LoginFailed"
USER_LOGOUT = "UserLogout"
PASSWORD_CHANGED = "PasswordChanged"
PASSWORD_RESET_REQUESTED = "PasswordResetRequested"

# =============================================================================
# Tenant Event Payloads
# =============================================================================


class TenantCreatedPayload(TypedDict):
    """Published when a new tenant organization is created.

    This event is published after the organization record is created in the
    database but before onboarding is complete.
    """

    organization_id: str
    name: str
    status: str
    organization_type_id: str | None
    subscription_tier: str | None
    primary_contact_email: str | None


class TenantOnboardedPayload(TypedDict):
    """Published when tenant onboarding completes successfully.

    This event is published after all onboarding steps complete: organization
    created, facility created, default roles created, admin user created in
    Cognito and PostgreSQL.
    """

    organization_id: str
    facility_id: str
    admin_user_id: str
    email: str


class TenantUpdatedPayload(TypedDict):
    """Published when a tenant organization is updated."""

    organization_id: str
    updated_fields: list[str]
    updated_by: str | None


class TenantSuspendedPayload(TypedDict):
    """Published when a tenant organization is suspended.

    Suspension blocks all user access to the tenant portal. Triggers session
    revocation for all users in the organization.
    """

    organization_id: str
    email: str
    status: str
    suspended_by: str | None
    suspension_reason: str | None


class TenantChurnedPayload(TypedDict):
    """Published when a tenant organization is churned.

    Churn is the final state - organization is no longer active. Triggers
    session revocation for all users in the organization.
    """

    organization_id: str
    email: str
    status: str
    churned_by: str | None
    churn_reason: str | None


class TenantReactivatedPayload(TypedDict):
    """Published when a suspended tenant is reactivated."""

    organization_id: str
    status: str
    reactivated_by: str | None


# =============================================================================
# User Event Payloads
# =============================================================================


class UserCreatedPayload(TypedDict):
    """Published when a new user account is created.

    User is created with active status and can log in immediately.
    """

    user_id: str
    email: str
    name: str
    organization_id: str | None
    role_id: str | None
    created_by: str | None


class UserInvitedPayload(TypedDict):
    """Published when an admin invites a new user.

    User is created with invited status and must accept invitation to activate.
    """

    user_id: str
    email: str
    name: str
    organization_id: str | None
    invitation_token: str
    invitation_expires_at: datetime
    invited_by: str | None


class UserDeactivatedPayload(TypedDict):
    """Published when a user is deactivated.

    Triggers session revocation for this user's refresh tokens.
    """

    user_id: str
    email: str
    organization_id: str | None
    deactivated_by: str | None
    deactivation_reason: str | None


class UserUpdatedPayload(TypedDict):
    """Published when a user profile is updated."""

    user_id: str
    organization_id: str | None
    updated_fields: list[str]
    updated_by: str | None


# =============================================================================
# Role Event Payloads
# =============================================================================


class RoleCreatedPayload(TypedDict):
    """Published when a new role is created."""

    role_id: str
    name: str
    organization_id: str | None
    is_system_role: bool
    permission_count: int
    created_by: str | None


class RoleUpdatedPayload(TypedDict):
    """Published when a role is updated.

    Includes both metadata updates (name, description) and permission changes.
    """

    role_id: str
    name: str
    organization_id: str | None
    updated_fields: list[str]
    permissions_updated: bool
    updated_by: str | None


class RoleDeactivatedPayload(TypedDict):
    """Published when a role is soft-deleted (deactivated)."""

    role_id: str
    name: str
    organization_id: str | None


class UserRoleAssignedPayload(TypedDict):
    """Published when a user's role assignment changes."""

    user_id: str
    role_id: str
    organization_id: str | None


class UserFacilityUpdatedPayload(TypedDict):
    """Published when a user's facility access list changes."""

    user_id: str
    facility_count: int
    organization_id: str | None


# =============================================================================
# Facility Event Payloads
# =============================================================================


class FacilityCreatedPayload(TypedDict):
    """Published when a new facility is created."""

    facility_id: str
    organization_id: str
    name: str
    facility_type: str
    address: str
    coordinates: dict[str, float] | None  # {"latitude": float, "longitude": float}
    created_by: str | None


class FacilityUpdatedPayload(TypedDict):
    """Published when a facility is updated."""

    facility_id: str
    organization_id: str
    name: str
    updated_fields: list[str]
    updated_by: str | None


class FacilityDeactivatedPayload(TypedDict):
    """Published when a facility is deactivated."""

    facility_id: str
    organization_id: str
    name: str
    deactivated_by: str | None
    deactivation_reason: str | None


# =============================================================================
# Auth Event Payloads
# =============================================================================


class LoginSuccessPayload(TypedDict):
    """Published when a user successfully authenticates."""

    user_id: str
    organization_id: str | None
    username: str
    authentication_provider: str  # "native", "saml", "oidc"
    ip_address: str | None
    user_agent: str | None


class LoginFailedPayload(TypedDict):
    """Published when authentication fails."""

    username: str
    failure_reason: str
    ip_address: str | None
    user_agent: str | None


class UserLogoutPayload(TypedDict):
    """Published when a user logs out.

    Triggers refresh token revocation for this session.
    """

    user_id: str
    organization_id: str | None


class PasswordChangedPayload(TypedDict):
    """Published when a user changes their password."""

    user_id: str
    email: str
    organization_id: str | None
    changed_by: str  # "self" or admin user_id
    force_password_change_cleared: bool


class PasswordResetRequestedPayload(TypedDict):
    """Published when a user requests a password reset.

    Cognito handles the verification code delivery directly. This event
    triggers a confirmation email notifying the user that a reset was requested.
    """

    user_id: str
    organization_id: str | None
    email: str


# =============================================================================
# Type Aliases
# =============================================================================

# Union type of all event payloads for type checking
EventPayload = (
    TenantCreatedPayload
    | TenantOnboardedPayload
    | TenantUpdatedPayload
    | TenantSuspendedPayload
    | TenantChurnedPayload
    | TenantReactivatedPayload
    | UserCreatedPayload
    | UserInvitedPayload
    | UserDeactivatedPayload
    | UserUpdatedPayload
    | UserRoleAssignedPayload
    | UserFacilityUpdatedPayload
    | RoleCreatedPayload
    | RoleUpdatedPayload
    | RoleDeactivatedPayload
    | FacilityCreatedPayload
    | FacilityUpdatedPayload
    | FacilityDeactivatedPayload
    | LoginSuccessPayload
    | LoginFailedPayload
    | UserLogoutPayload
    | PasswordChangedPayload
    | PasswordResetRequestedPayload
)

# All event names for validation (23 total: 6 tenant + 6 user + 3 role + 3 facility + 5 auth)
ALL_EVENTS = [
    TENANT_CREATED,
    TENANT_ONBOARDED,
    TENANT_UPDATED,
    TENANT_SUSPENDED,
    TENANT_CHURNED,
    TENANT_REACTIVATED,
    USER_CREATED,
    USER_INVITED,
    USER_DEACTIVATED,
    USER_UPDATED,
    USER_ROLE_ASSIGNED,
    USER_FACILITY_UPDATED,
    ROLE_CREATED,
    ROLE_UPDATED,
    ROLE_DEACTIVATED,
    FACILITY_CREATED,
    FACILITY_UPDATED,
    FACILITY_DEACTIVATED,
    LOGIN_SUCCESS,
    LOGIN_FAILED,
    USER_LOGOUT,
    PASSWORD_CHANGED,
    PASSWORD_RESET_REQUESTED,
]

# Total: 23 events
