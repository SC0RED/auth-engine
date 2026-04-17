"""Pydantic schemas for user management module."""

from src.user_management.schemas.facility import (
    FacilityCreate,
    FacilityResponse,
    FacilityUpdate,
)
from src.user_management.schemas.onboarding import (
    OnboardingRequest,
    OnboardingResponse,
)
from src.user_management.schemas.organization import (
    ManagementConfigResponse,
    ManagementConfigUpdate,
    OrganizationCreate,
    OrganizationResponse,
    OrganizationStatusUpdate,
    OrganizationUpdate,
)
from src.user_management.schemas.role import (
    RoleCreate,
    RoleListResponse,
    RolePermissionPayload,
    RolePermissionResponse,
    RoleResponse,
    RoleUpdate,
)
from src.user_management.schemas.screen import (
    ScreenListResponse,
    ScreenResponse,
)
from src.user_management.schemas.user import (
    UserCreate,
    UserFacilityAssignment,
    UserInviteRequest,
    UserListResponse,
    UserResponse,
    UserRoleAssignment,
    UserUpdate,
)

__all__ = [
    "FacilityCreate",
    "FacilityResponse",
    "FacilityUpdate",
    "ManagementConfigResponse",
    "ManagementConfigUpdate",
    "OnboardingRequest",
    "OnboardingResponse",
    "OrganizationCreate",
    "OrganizationResponse",
    "OrganizationStatusUpdate",
    "OrganizationUpdate",
    "RoleCreate",
    "RoleListResponse",
    "RolePermissionPayload",
    "RolePermissionResponse",
    "RoleResponse",
    "RoleUpdate",
    "ScreenListResponse",
    "ScreenResponse",
    "UserCreate",
    "UserFacilityAssignment",
    "UserInviteRequest",
    "UserListResponse",
    "UserResponse",
    "UserRoleAssignment",
    "UserUpdate",
]
