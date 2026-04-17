"""Authentication models for Cognito user claims.

When API Gateway validates a Cognito JWT token, it passes the decoded
claims to the Lambda function in the request context. These models
represent the user identity extracted from those claims.

The application extends standard Cognito claims with custom application-level
claims for tenant context, role-based access control, and facility access.
"""

from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, Field


class UserClaims(BaseModel):
    """User identity claims extracted from Cognito JWT with application extensions.

    These claims are populated by the API Gateway Cognito Authorizer
    and passed to the Lambda via the request context. The application adds
    custom claims for multi-tenant isolation and permission enforcement.

    Attributes:
        sub: Cognito user subject identifier (unique per user).
        email: User email address.
        email_verified: Whether the email has been verified.
        cognito_username: Cognito username.
        user_id: Internal user ID (maps to users.id).
        organization_id: Tenant organization ID for RLS context.
        role_id: User's role ID for permission lookups.
        is_internal: Whether user is an internal admin (bypasses RLS).
        facility_ids: List of facility IDs user has access to.
        authentication_provider: Authentication provider (cognito, sso, etc).
    """

    sub: str = Field(description="Cognito user subject identifier")
    email: str = Field(default="", description="User email address")
    email_verified: bool = Field(default=False, description="Email verification status")
    cognito_username: str = Field(default="", description="Cognito username")
    user_id: UUID | None = Field(default=None, description="Internal user ID")
    organization_id: UUID | None = Field(default=None, description="Tenant organization ID")
    role_id: UUID | None = Field(default=None, description="User role ID")
    is_internal: bool = Field(default=False, description="Internal admin flag")
    facility_ids: Annotated[
        list[UUID],
        Field(default_factory=list, description="Accessible facility IDs"),
    ]
    has_all_facility_access: bool = Field(
        default=False,
        description="Whether user has access to all facilities (TENANT_ADMIN)",
    )
    authentication_provider: str = Field(default="cognito", description="Authentication provider")
