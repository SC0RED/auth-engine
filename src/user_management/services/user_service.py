"""User business logic service.

Handles user lifecycle management, role assignment, facility access,
and invitation workflows. Supports both direct user creation (admin sets password)
and invitation flow (user sets own password via signup link).
"""

from __future__ import annotations

import secrets
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from botocore.exceptions import BotoCoreError, ClientError
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.events.publisher import publish_event
from src.core.utils.pagination import paginate_query
from src.exceptions import (
    ConflictError,
    NotFoundError,
    AppError,
    ValidationError,
)
from src.logging import get_logger
from src.user_management.error_codes import (
    USER_EMAIL_EXISTS,
    USER_LAST_ADMIN,
    USER_ROLE_MISMATCH,
    USER_USERNAME_EXISTS,
)
from src.user_management.events import catalog
from src.user_management.models.facility import Facility
from src.user_management.models.organization import Organization
from src.user_management.models.role import Role
from src.user_management.models.user import User
from src.user_management.schemas.user import (
    UserCreate,
    UserInviteRequest,
    UserUpdate,
)
from src.user_management.services.cognito_service import CognitoService

logger = get_logger(__name__)

INVITATION_TOKEN_EXPIRY_HOURS = 72


def _extract_cognito_sub(result: dict[str, Any], *, fallback: str) -> str:
    """Extract the Cognito sub from an admin_create_user response."""
    user_data: dict[str, Any] = result.get("User", {})
    attributes: list[dict[str, str]] = user_data.get("Attributes", [])
    for attr in attributes:
        if attr["Name"] == "sub":
            return attr["Value"]
    return fallback


class UserService:
    """Service for user lifecycle management and access control."""

    def __init__(
        self,
        session: AsyncSession,
        cognito: CognitoService | None = None,
    ) -> None:
        self.session = session
        self.cognito = cognito

    async def create_user_direct(
        self,
        data: UserCreate,
        organization_id: UUID | None,
        *,
        is_internal: bool = False,
    ) -> User:
        """Create user with password (direct creation mode).

        Admin sets password, user forced to change on first login.
        Credentials shared offline.

        Args:
            data: User creation data with password.
            organization_id: Organization ID (null for internal users).
            is_internal: Whether this is an internal App user.

        Returns:
            The created user.

        Raises:
            ConflictError: If email or username already exists.
            ValidationError: If role doesn't belong to organization.
        """
        await self._validate_unique_email_username(data.email, data.username)
        if organization_id:
            await self._validate_organization_exists(organization_id)
        await self._validate_role_organization(data.role_id, organization_id)
        if organization_id:
            await self._validate_facilities_belong_to_org(data.facility_access, organization_id)
        # Create user in Cognito first
        cognito_user_id = f"cognito-{data.username}"
        if self.cognito:
            result = await self.cognito.admin_create_user(
                username=data.username,
                email=data.email,
                temporary_password=data.password,
            )
            cognito_user_id = _extract_cognito_sub(result, fallback=data.username)

        # Create user in database
        user = User(
            email=data.email,
            username=data.username,
            name=data.name,
            title=data.title,
            cognito_sub=cognito_user_id,
            organization_id=organization_id,
            role_id=data.role_id,
            facility_access=(
                [str(fid) for fid in data.facility_access] if data.facility_access else None
            ),
            status="active",
            is_active=True,
            is_internal=is_internal,
            force_password_change=data.force_password_change,
        )

        self.session.add(user)
        await self.session.flush()
        await self.session.refresh(user)

        # Publish event
        publish_event(
            catalog.USER_CREATED,
            {
                "user_id": str(user.id),
                "email": user.email,
                "name": user.name,
                "organization_id": str(organization_id) if organization_id else None,
                "role_id": str(user.role_id),
                "status": user.status,
            },
        )

        return user

    async def create_user_invitation(
        self,
        data: UserInviteRequest,
        organization_id: UUID | None,
        *,
        is_internal: bool = False,
    ) -> tuple[User, str]:
        """Create user via invitation (invitation mode).

        Generate 72-hour token, user sets own password via signup link.

        Args:
            data: User invitation data without password.
            organization_id: Organization ID (null for internal users).
            is_internal: Whether this is an internal App user.

        Returns:
            Tuple of (created user, invitation token).

        Raises:
            ConflictError: If email or username already exists.
            ValidationError: If role doesn't belong to organization.
        """
        await self._validate_unique_email_username(data.email, data.username)
        if organization_id:
            await self._validate_organization_exists(organization_id)
        await self._validate_role_organization(data.role_id, organization_id)
        if organization_id:
            await self._validate_facilities_belong_to_org(data.facility_access, organization_id)

        # Generate invitation token
        token = secrets.token_urlsafe(32)
        expires_at = datetime.now(UTC) + timedelta(hours=INVITATION_TOKEN_EXPIRY_HOURS)

        # Create user in database
        user = User(
            email=data.email,
            username=data.username,
            name=data.name,
            title=data.title,
            cognito_sub=f"pending-{data.username}",  # Placeholder until invitation accepted
            organization_id=organization_id,
            role_id=data.role_id,
            facility_access=(
                [str(fid) for fid in data.facility_access] if data.facility_access else None
            ),
            status="invited",
            is_active=False,
            is_internal=is_internal,
            invitation_token=token,
            invitation_expires_at=expires_at,
        )

        self.session.add(user)
        await self.session.flush()
        await self.session.refresh(user)

        # Publish event
        publish_event(
            catalog.USER_INVITED,
            {
                "user_id": str(user.id),
                "email": user.email,
                "name": user.name,
                "invitation_token": token,
                "invitation_expires_at": expires_at.isoformat(),
                "organization_id": str(organization_id) if organization_id else None,
            },
        )

        return user, token

    async def get_user(
        self,
        user_id: UUID,
        organization_id: UUID | None = None,
    ) -> User:
        """Get user by ID.

        Args:
            user_id: User ID to fetch.
            organization_id: When set, enforce the user belongs to this org.

        Returns:
            The user.

        Raises:
            NotFoundError: If user not found.
        """
        query = select(User).where(User.id == user_id)
        if organization_id is not None:
            query = query.where(User.organization_id == organization_id)

        result = await self.session.execute(query)
        user = result.scalar_one_or_none()

        if not user:
            raise NotFoundError(f"User {user_id} not found")

        return user

    async def list_users(
        self,
        organization_id: UUID | None = None,
        role_id: UUID | None = None,
        status: str | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[User], int]:
        """List users with optional filters.

        Args:
            organization_id: Filter by organization.
            role_id: Filter by role.
            status: Filter by status.
            search: Search by name/email/username.
            page: Page number (1-indexed).
            page_size: Results per page.

        Returns:
            Tuple of (users list, total count).
        """
        query = select(User).order_by(User.created_at.desc())

        # Apply filters
        if organization_id:
            query = query.where(User.organization_id == organization_id)
        if role_id:
            query = query.where(User.role_id == role_id)
        if status:
            query = query.where(User.status == status)
        if search:
            search_pattern = f"%{search}%"
            query = query.where(
                or_(
                    User.name.ilike(search_pattern),
                    User.email.ilike(search_pattern),
                    User.username.ilike(search_pattern),
                )
            )

        return await paginate_query(self.session, query, page=page, page_size=page_size)

    async def update_user(
        self,
        user_id: UUID,
        data: UserUpdate,
        *,
        is_self_service: bool = False,
        organization_id: UUID | None = None,
    ) -> User:
        """Update user profile.

        Args:
            user_id: User ID to update.
            data: Update data.
            is_self_service: If True, restrict to name/title only.
            organization_id: Optional org scope for RLS filtering.

        Returns:
            The updated user.

        Raises:
            NotFoundError: If user not found.
            ValidationError: If trying to modify restricted fields in self-service.
        """
        user = await self.get_user(user_id, organization_id=organization_id)

        # Self-service restrictions
        if is_self_service:
            if data.email is not None:
                raise ValidationError("Cannot change email in self-service mode")
            if data.status is not None:
                raise ValidationError("Cannot change status in self-service mode")

        # Apply updates
        if data.name is not None:
            user.name = data.name
        if data.title is not None:
            user.title = data.title
        if not is_self_service:
            if data.email is not None:
                await self._validate_unique_email_username(
                    data.email, user.username, exclude_user_id=user_id
                )
                user.email = data.email
            if data.status is not None:
                user.status = data.status
                user.is_active = data.status == "active"

        await self.session.flush()

        publish_event(
            catalog.USER_UPDATED,
            {
                "user_id": str(user.id),
                "email": user.email,
                "organization_id": str(user.organization_id) if user.organization_id else None,
                "updated_fields": list(data.model_dump(exclude_unset=True).keys()),
                "is_self_service": is_self_service,
            },
        )

        return user

    async def deactivate_user(self, user_id: UUID, organization_id: UUID | None = None) -> User:
        """Deactivate user (soft delete).

        Args:
            user_id: User ID to deactivate.
            organization_id: Optional org scope for RLS filtering.

        Returns:
            The deactivated user.

        Raises:
            NotFoundError: If user not found.
        """
        user = await self.get_user(user_id, organization_id=organization_id)

        # Check if this is the last active admin in the organization
        if user.is_default_admin and user.organization_id:
            result = await self.session.execute(
                select(func.count())
                .select_from(User)
                .where(
                    User.organization_id == user.organization_id,
                    User.is_active.is_(True),
                    User.is_default_admin.is_(True),
                    User.id != user_id,
                ),
            )
            other_admins = result.scalar() or 0
            if other_admins == 0:
                raise ValidationError(
                    "Cannot deactivate the last admin user",
                    error_code=USER_LAST_ADMIN,
                )

        user.status = "deactivated"
        user.is_active = False

        # Delete in Cognito (no disable/revoke methods available)
        if self.cognito:
            try:
                await self.cognito.admin_delete_user(user.email)
            except (ClientError, BotoCoreError, AppError) as e:
                logger.warning(f"Failed to delete Cognito user: {e}")

        await self.session.flush()

        # Publish event
        publish_event(
            catalog.USER_DEACTIVATED,
            {
                "user_id": str(user.id),
                "email": user.email,
                "organization_id": str(user.organization_id) if user.organization_id else None,
                "deactivation_reason": "Manual deactivation",
            },
        )

        return user

    async def assign_role(
        self,
        user_id: UUID,
        role_id: UUID,
        organization_id: UUID | None = None,
    ) -> User:
        """Assign role to user.

        Args:
            user_id: User ID.
            role_id: Role ID to assign.
            organization_id: Optional org scope for RLS filtering.

        Returns:
            The updated user.

        Raises:
            NotFoundError: If user or role not found.
            ValidationError: If role doesn't belong to same organization.
        """
        user = await self.get_user(user_id, organization_id=organization_id)

        # Validate role exists and matches organization
        await self._validate_role_organization(role_id, user.organization_id)

        user.role_id = role_id
        await self.session.flush()

        publish_event(
            catalog.USER_ROLE_ASSIGNED,
            {
                "user_id": str(user.id),
                "role_id": str(role_id),
                "organization_id": str(user.organization_id) if user.organization_id else None,
            },
        )

        return user

    async def assign_facility_access(
        self,
        user_id: UUID,
        facility_access: list[UUID],
        organization_id: UUID | None = None,
    ) -> User:
        """Assign facility access to user.

        Args:
            user_id: User ID.
            facility_access: List of facility IDs to grant access to.
            organization_id: Optional org scope for RLS filtering.

        Returns:
            The updated user.

        Raises:
            NotFoundError: If user not found.
            ValidationError: If facilities don't belong to user's organization.
        """
        user = await self.get_user(user_id, organization_id=organization_id)

        # Validate facilities belong to user's organization
        if user.organization_id:
            await self._validate_facilities_belong_to_org(facility_access, user.organization_id)

        user.facility_access = [str(fid) for fid in facility_access] if facility_access else None
        await self.session.flush()

        publish_event(
            catalog.USER_FACILITY_UPDATED,
            {
                "user_id": str(user.id),
                "facility_count": len(facility_access),
                "organization_id": str(user.organization_id) if user.organization_id else None,
            },
        )

        return user

    async def _validate_unique_email_username(
        self,
        email: str,
        username: str,
        exclude_user_id: UUID | None = None,
    ) -> None:
        """Validate email and username are unique.

        Args:
            email: Email to check.
            username: Username to check.
            exclude_user_id: User ID to exclude from check (for updates).

        Raises:
            ConflictError: If email or username already exists.
        """
        # Check email
        query = select(User).where(User.email == email)
        if exclude_user_id:
            query = query.where(User.id != exclude_user_id)
        result = await self.session.execute(query)
        if result.scalar_one_or_none():
            raise ConflictError("Email already exists", error_code=USER_EMAIL_EXISTS)

        # Check username
        query = select(User).where(User.username == username)
        if exclude_user_id:
            query = query.where(User.id != exclude_user_id)
        result = await self.session.execute(query)
        if result.scalar_one_or_none():
            raise ConflictError("Username already exists", error_code=USER_USERNAME_EXISTS)

    async def _validate_role_organization(
        self,
        role_id: UUID,
        organization_id: UUID | None,
    ) -> None:
        """Validate role belongs to same organization (or is internal).

        Args:
            role_id: Role ID to check.
            organization_id: Expected organization ID.

        Raises:
            NotFoundError: If role not found.
            ValidationError: If role doesn't belong to organization.
        """
        result = await self.session.execute(select(Role).where(Role.id == role_id))
        role = result.scalar_one_or_none()

        if not role:
            raise NotFoundError(f"Role {role_id} not found")

        # Internal roles can be assigned to any user
        if role.is_internal:
            return

        # Otherwise, role must belong to same organization
        if role.organization_id != organization_id:
            raise ValidationError(
                "Role does not belong to same organization as user",
                error_code=USER_ROLE_MISMATCH,
            )

    async def _validate_organization_exists(self, organization_id: UUID) -> None:
        """Validate that an organization exists.

        Args:
            organization_id: Organization UUID to check.

        Raises:
            NotFoundError: If organization not found.
        """
        result = await self.session.execute(
            select(Organization).where(Organization.id == organization_id)
        )
        if result.scalar_one_or_none() is None:
            raise NotFoundError(
                f"Organization {organization_id} not found",
                resource_type="Organization",
                resource_id=str(organization_id),
            )

    async def _validate_facilities_belong_to_org(
        self,
        facility_ids: list[UUID],
        organization_id: UUID,
    ) -> None:
        """Validate all facilities belong to the organization.

        Args:
            facility_ids: List of facility IDs to check.
            organization_id: Expected organization ID.

        Raises:
            ValidationError: If any facility doesn't belong to organization.
        """
        if not facility_ids:
            return

        result = await self.session.execute(select(Facility).where(Facility.id.in_(facility_ids)))
        facilities = result.scalars().all()

        if len(facilities) != len(facility_ids):
            found_ids = {f.id for f in facilities}
            missing_ids = [str(fid) for fid in facility_ids if fid not in found_ids]
            raise NotFoundError(
                "One or more facilities not found",
                resource_type="Facility",
                resource_id=", ".join(missing_ids),
            )

        for facility in facilities:
            if facility.organization_id != organization_id:
                raise ValidationError(
                    "All facilities must belong to the same organization as the user"
                )
