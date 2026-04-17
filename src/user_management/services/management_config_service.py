"""Management configuration service.

Get and update governance flags for parent organizations,
with propagation to child organizations.
"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.exceptions import NotFoundError
from src.logging import get_logger
from src.user_management.models.organization import Organization
from src.user_management.schemas.organization import (
    ManagementConfigResponse,
    ManagementConfigUpdate,
)

logger = get_logger(__name__)

_CONFIG_FIELDS = (
    "can_manage_child_roles",
    "can_manage_child_users",
    "can_view_child_dashboard",
    "can_receive_child_alerts",
)


class ManagementConfigService:
    """Service for organization management configuration."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_management_config(self, organization_id: UUID) -> ManagementConfigResponse:
        """Get management config flags for an organization.

        Args:
            organization_id: The organization UUID.

        Returns:
            Management config response.

        Raises:
            NotFoundError: If organization not found.
        """
        result = await self.session.execute(
            select(Organization).where(Organization.id == organization_id)
        )
        org = result.scalar_one_or_none()
        if org is None:
            raise NotFoundError(
                f"Organization {organization_id} not found",
                resource_type="Organization",
                resource_id=str(organization_id),
            )

        return ManagementConfigResponse(
            organization_id=org.id,
            can_manage_child_roles=org.can_manage_child_roles,
            can_manage_child_users=org.can_manage_child_users,
            can_view_child_dashboard=org.can_view_child_dashboard,
            can_receive_child_alerts=org.can_receive_child_alerts,
        )

    async def update_management_config(
        self,
        organization_id: UUID,
        data: ManagementConfigUpdate,
    ) -> ManagementConfigResponse:
        """Update management config flags and propagate to children.

        Args:
            organization_id: The organization UUID.
            data: Config fields to update.

        Returns:
            Updated management config response.

        Raises:
            NotFoundError: If organization not found.
        """
        result = await self.session.execute(
            select(Organization).where(Organization.id == organization_id)
        )
        org = result.scalar_one_or_none()
        if org is None:
            raise NotFoundError(
                f"Organization {organization_id} not found",
                resource_type="Organization",
                resource_id=str(organization_id),
            )

        updates = data.model_dump(exclude_unset=True)
        for field, value in updates.items():
            setattr(org, field, value)

        await self.session.flush()

        if updates:
            await self._propagate_to_children(organization_id, updates)

        logger.info(
            "Management config updated",
            extra={"organization_id": str(organization_id), "fields": list(updates.keys())},
        )

        return ManagementConfigResponse(
            organization_id=org.id,
            can_manage_child_roles=org.can_manage_child_roles,
            can_manage_child_users=org.can_manage_child_users,
            can_view_child_dashboard=org.can_view_child_dashboard,
            can_receive_child_alerts=org.can_receive_child_alerts,
        )

    async def _propagate_to_children(
        self,
        organization_id: UUID,
        updates: dict[str, bool],
    ) -> None:
        """Propagate config changes to direct child organizations.

        Args:
            organization_id: Parent organization UUID.
            updates: Config fields that changed.
        """
        valid_updates = {k: v for k, v in updates.items() if k in _CONFIG_FIELDS}
        if not valid_updates:
            return

        await self.session.execute(
            update(Organization)
            .where(Organization.parent_id == organization_id)
            .values(**valid_updates)
        )
