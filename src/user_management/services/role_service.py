"""Role business logic service.

Handles custom role creation, permission assignment, and system role protection.
System roles (SUPER_ADMIN, TENANT_ADMIN, VIEWER) are read-only and cannot be
modified or deleted.
"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.events.publisher import publish_event
from src.core.middleware.permissions import invalidate_role_cache
from src.core.utils.pagination import paginate_query
from src.exceptions import ConflictError, NotFoundError, ValidationError
from src.logging import get_logger
from src.user_management.error_codes import (
    ROLE_HAS_USERS,
    ROLE_IS_SYSTEM,
    ROLE_NAME_EXISTS,
)
from src.user_management.events import catalog
from src.user_management.models.role import Role
from src.user_management.models.role_permission import RolePermission
from src.user_management.models.screen import Screen
from src.user_management.models.user import User
from src.user_management.schemas.role import (
    RoleCreate,
    RolePermissionPayload,
    RoleUpdate,
)

logger = get_logger(__name__)

SYSTEM_ROLES = {"SUPER_ADMIN", "TENANT_ADMIN", "VIEWER"}


class RoleService:
    """Service for role management and permission assignment."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_role(
        self,
        data: RoleCreate,
        organization_id: UUID | None,
        *,
        is_internal: bool = False,
    ) -> Role:
        """Create custom role with permissions.

        System roles cannot be created via API.

        Args:
            data: Role creation data.
            organization_id: Organization ID (null for internal roles).
            is_internal: Whether this is an internal role.

        Returns:
            The created role.

        Raises:
            ConflictError: If role name already exists in organization.
            ValidationError: If screens are invalid for role type.
        """
        await self._validate_unique_role_name(data.name, organization_id)
        await self._validate_permissions(data.permissions, is_internal)

        role = Role(
            name=data.name,
            description=data.description,
            organization_id=organization_id,
            is_system_role=False,
            is_internal=is_internal,
            is_active=True,
        )

        self.session.add(role)
        await self.session.flush()

        # Create permissions
        if data.permissions:
            await self._update_role_permissions(role.id, data.permissions)

        # Refresh role to load permissions relationship for serialization
        await self.session.refresh(role, attribute_names=["permissions"])

        publish_event(
            catalog.ROLE_CREATED,
            {
                "role_id": str(role.id),
                "name": role.name,
                "organization_id": str(organization_id) if organization_id else None,
                "permission_count": len(data.permissions),
                "is_system_role": False,
            },
        )

        logger.info(
            "Role created",
            extra={"role_id": str(role.id), "role_name": role.name},
        )

        return role

    async def get_role(
        self,
        role_id: UUID,
        organization_id: UUID | None = None,
    ) -> Role:
        """Get a role by ID.

        Args:
            role_id: The role UUID.
            organization_id: When set, enforce the role belongs to this org.

        Returns:
            The role.

        Raises:
            NotFoundError: If role not found.
        """
        query = select(Role).where(Role.id == role_id, Role.is_active.is_(True))
        if organization_id is not None:
            query = query.where(Role.organization_id == organization_id)

        result = await self.session.execute(query)
        role = result.scalar_one_or_none()

        if not role:
            raise NotFoundError(f"Role {role_id} not found")

        return role

    async def list_roles(
        self,
        *,
        organization_id: UUID | None = None,
        include_system_roles: bool = True,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[Role], int]:
        """List roles with optional filters and pagination.

        Args:
            organization_id: Filter by organization (null for internal roles).
            include_system_roles: Whether to include system roles.
            page: Page number (1-indexed).
            page_size: Items per page.

        Returns:
            Tuple of (roles list, total count).
        """
        query = select(Role).where(Role.is_active.is_(True))

        if organization_id is not None:
            query = query.where(Role.organization_id == organization_id)

        if not include_system_roles:
            query = query.where(Role.is_system_role.is_(False))

        query = query.order_by(Role.name)

        return await paginate_query(self.session, query, page=page, page_size=page_size)

    async def update_role(
        self,
        role_id: UUID,
        data: RoleUpdate,
        *,
        is_internal: bool = False,
        organization_id: UUID | None = None,
    ) -> Role:
        """Update role name, description, or permissions.

        System roles cannot be updated.

        Args:
            role_id: The role UUID.
            data: Update data.
            is_internal: Whether this is an internal role.
            organization_id: Optional org scope for RLS filtering.

        Returns:
            The updated role.

        Raises:
            NotFoundError: If role not found.
            ValidationError: If role is a system role.
            ConflictError: If new name conflicts.
        """
        role = await self.get_role(role_id, organization_id=organization_id)

        if role.is_system_role:
            raise ValidationError(
                "System roles cannot be modified",
                error_code=ROLE_IS_SYSTEM,
            )

        update_fields = data.model_dump(exclude_unset=True, exclude={"permissions"})

        # Check name uniqueness if changing
        if "name" in update_fields and update_fields["name"] != role.name:
            await self._validate_unique_role_name(
                update_fields["name"],
                role.organization_id,
                exclude_role_id=role_id,
            )

        # Update basic fields
        for field, value in update_fields.items():
            setattr(role, field, value)

        # Update permissions if provided
        if data.permissions is not None:
            await self._validate_permissions(data.permissions, is_internal)
            await self._update_role_permissions(role_id, data.permissions)

        await self.session.flush()

        publish_event(
            catalog.ROLE_UPDATED,
            {
                "role_id": str(role.id),
                "name": role.name,
                "organization_id": str(role.organization_id) if role.organization_id else None,
                "updated_fields": list(update_fields.keys()),
                "permissions_updated": data.permissions is not None,
            },
        )

        logger.info(
            "Role updated",
            extra={"role_id": str(role.id), "role_name": role.name},
        )

        return role

    async def delete_role(self, role_id: UUID, organization_id: UUID | None = None) -> None:
        """Soft delete role.

        System roles cannot be deleted.
        Roles with active users cannot be deleted.

        Args:
            role_id: The role UUID.
            organization_id: Optional org scope for RLS filtering.

        Raises:
            NotFoundError: If role not found.
            ValidationError: If role is system role or has active users.
        """
        role = await self.get_role(role_id, organization_id=organization_id)

        if role.is_system_role:
            raise ValidationError(
                "System roles cannot be deleted",
                error_code=ROLE_IS_SYSTEM,
            )

        # Check if role has active users
        result = await self.session.execute(
            select(func.count())
            .select_from(User)
            .where(
                User.role_id == role_id,
                User.is_active.is_(True),
            ),
        )
        user_count = result.scalar()

        if user_count and user_count > 0:
            raise ValidationError(
                f"Cannot delete role with {user_count} active users",
                error_code=ROLE_HAS_USERS,
            )

        role.is_active = False
        await self.session.flush()

        publish_event(
            catalog.ROLE_DEACTIVATED,
            {
                "role_id": str(role.id),
                "name": role.name,
                "organization_id": str(role.organization_id) if role.organization_id else None,
            },
        )

        logger.info(
            "Role deleted",
            extra={"role_id": str(role.id), "role_name": role.name},
        )

    async def _update_role_permissions(
        self,
        role_id: UUID,
        permissions: list[RolePermissionPayload],
    ) -> None:
        """Replace role permissions.

        Deletes existing permissions and creates new ones.

        Args:
            role_id: The role UUID.
            permissions: New permissions to assign.
        """
        # Delete existing permissions
        await self.session.execute(delete(RolePermission).where(RolePermission.role_id == role_id))

        # Create new permissions for each screen
        for perm in permissions:
            # Look up screen by code
            screen_result = await self.session.execute(
                select(Screen).where(Screen.code == perm.screen_code)
            )
            screen = screen_result.scalar_one_or_none()
            if not screen:
                raise ValidationError(f"Screen with code {perm.screen_code} not found")

            role_permission = RolePermission(
                role_id=role_id,
                screen_id=screen.id,
                can_view=perm.can_view,
                can_create=perm.can_create,
                can_edit=perm.can_edit,
                can_delete=perm.can_delete,
            )
            self.session.add(role_permission)

        await self.session.flush()

        # Invalidate cached permissions for this role
        invalidate_role_cache(role_id)

    async def _validate_unique_role_name(
        self,
        name: str,
        organization_id: UUID | None,
        *,
        exclude_role_id: UUID | None = None,
    ) -> None:
        """Validate role name is unique within organization.

        Args:
            name: Role name to check.
            organization_id: Organization ID (null for internal roles).
            exclude_role_id: Optional role ID to exclude from check (for updates).

        Raises:
            ConflictError: If role name already exists.
        """
        query = select(Role).where(
            Role.name == name,
            Role.organization_id == organization_id,
            Role.is_active.is_(True),
        )

        if exclude_role_id:
            query = query.where(Role.id != exclude_role_id)

        result = await self.session.execute(query)
        existing_role = result.scalar_one_or_none()

        if existing_role:
            raise ConflictError(
                "Role name already exists in this organization",
                error_code=ROLE_NAME_EXISTS,
            )

    async def _validate_permissions(
        self,
        permissions: list[RolePermissionPayload],
        is_internal: bool,
    ) -> None:
        """Validate permission screen codes exist, are active, and match role type.

        Internal roles can only have internal screens.
        Tenant roles can only have tenant screens.

        Args:
            permissions: Permissions to validate.
            is_internal: Whether this is an internal role.

        Raises:
            ValidationError: If screens don't exist, are inactive, are
                duplicated, or don't match role type.
        """
        if not permissions:
            return

        screen_codes = [perm.screen_code for perm in permissions]

        # Check for duplicate screen codes in payload
        if len(screen_codes) != len(set(screen_codes)):
            seen: set[str] = set()
            duplicates: list[str] = []
            for code in screen_codes:
                if code in seen:
                    duplicates.append(code)
                seen.add(code)
            raise ValidationError(
                f"Duplicate screen codes in permissions: {', '.join(duplicates)}",
            )

        # Check all screens exist
        result = await self.session.execute(
            select(Screen).where(Screen.code.in_(screen_codes)),
        )
        screens = result.scalars().all()

        if len(screens) != len(screen_codes):
            found_codes = {screen.code for screen in screens}
            missing_codes = set(screen_codes) - found_codes
            raise ValidationError(f"Screens not found: {', '.join(missing_codes)}")

        # Validate screens are active and match role type
        for screen in screens:
            if not screen.is_active:
                raise ValidationError(
                    f"Screen is inactive and cannot be assigned: {screen.code}",
                )
            if is_internal and not screen.is_internal:
                raise ValidationError(
                    f"Internal roles cannot have tenant screen: {screen.code}",
                )
            if not is_internal and screen.is_internal:
                raise ValidationError(
                    f"Tenant roles cannot have internal screen: {screen.code}",
                )
