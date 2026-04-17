"""Organization business logic service.

CRUD operations, ltree path management, and status transitions
for organizations (tenants).
"""

from __future__ import annotations

import re
from uuid import UUID

from sqlalchemy import String, cast, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy_utils import Ltree

from src.core.events.publisher import publish_event
from src.core.utils.pagination import paginate_query
from src.exceptions import ConflictError, NotFoundError, ValidationError
from src.logging import get_logger
from src.user_management.error_codes import (
    ORG_HAS_ACTIVE_CHILDREN,
    ORG_INVALID_STATUS_TRANSITION,
    ORG_NAME_EXISTS,
)
from src.user_management.events import catalog
from src.user_management.models.organization import Organization
from src.user_management.schemas.organization import (
    OrganizationCreate,
    OrganizationUpdate,
)

logger = get_logger(__name__)

_VALID_TRANSITIONS: dict[str, set[str]] = {
    "active": {"suspended"},
    "suspended": {"active", "churned"},
}


class OrganizationService:
    """Service for organization CRUD, hierarchy, and status management."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_organization(self, data: OrganizationCreate) -> Organization:
        """Create a new organization with ltree path.

        Args:
            data: Organization creation data.

        Returns:
            The created organization.

        Raises:
            ConflictError: If an organization with the same name already exists.
        """
        await self._validate_unique_name(data.name)
        org = Organization(
            name=data.name,
            organization_type_id=data.organization_type_id,
            tenant_type=data.tenant_type,
            parent_id=data.parent_id,
            subscription_tier=data.subscription_tier,
            primary_contact_email=data.primary_contact_email,
            billing_contact_email=data.billing_contact_email,
            contract_start=data.contract_start,
            contract_end=data.contract_end,
            settings=data.settings,
            status="active",
            is_active=True,
            path=Ltree("placeholder"),  # Will be set after flush
            depth=0,
        )
        self.session.add(org)
        await self.session.flush()

        slug = self._generate_slug(data.name, org.id)
        path, depth = await self._build_path(slug, data.parent_id)
        org.path = Ltree(path)
        org.depth = depth

        await self.session.flush()

        publish_event(
            catalog.TENANT_CREATED,
            {
                "organization_id": str(org.id),
                "name": org.name,
                "status": org.status,
                "organization_type_id": (
                    str(org.organization_type_id) if org.organization_type_id else None
                ),
                "subscription_tier": org.subscription_tier,
                "primary_contact_email": org.primary_contact_email,
            },
        )

        logger.info(
            "Organization created",
            extra={"organization_id": str(org.id), "path": org.path},
        )
        return org

    async def get_organization(self, organization_id: UUID) -> Organization:
        """Get an organization by ID.

        Args:
            organization_id: The organization UUID.

        Returns:
            The organization.

        Raises:
            NotFoundError: If not found.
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
        return org

    async def update_organization(
        self, organization_id: UUID, data: OrganizationUpdate
    ) -> Organization:
        """Update an organization.

        If name changes, cascades path update to all descendants.

        Args:
            organization_id: The organization UUID.
            data: Fields to update.

        Returns:
            The updated organization.
        """
        org = await self.get_organization(organization_id)
        old_path = org.path

        update_data = data.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(org, field, value)

        if "name" in update_data:
            new_slug = self._generate_slug(str(data.name), org.id)
            if org.parent_id is not None:
                parent = await self.get_organization(org.parent_id)
                new_path = f"{parent.path!s}.{new_slug}"
            else:
                new_path = new_slug
            org.path = Ltree(new_path)
            await self.session.flush()
            await self._cascade_path_update(org, old_path, new_path)

        await self.session.flush()
        await self.session.refresh(org)

        logger.info(
            "Organization updated",
            extra={"organization_id": str(org.id)},
        )
        return org

    async def update_status(self, organization_id: UUID, new_status: str) -> Organization:
        """Update organization status with transition validation.

        Args:
            organization_id: The organization UUID.
            new_status: Target status.

        Returns:
            The updated organization.

        Raises:
            ValidationError: If transition is invalid.
            ConflictError: If org has active children (for suspend/churn).
        """
        org = await self.get_organization(organization_id)
        self._validate_status_transition(org.status, new_status)

        if new_status in ("suspended", "churned"):
            await self._validate_no_active_children(organization_id)

        org.status = new_status
        org.is_active = new_status == "active"
        await self.session.flush()

        event_map = {
            "suspended": catalog.TENANT_SUSPENDED,
            "churned": catalog.TENANT_CHURNED,
            "active": catalog.TENANT_REACTIVATED,
        }
        publish_event(
            event_map[new_status],
            {
                "organization_id": str(org.id),
                "email": org.primary_contact_email,
                "name": org.name,
                "status": new_status,
                "suspension_reason": None if new_status != "suspended" else "Manual suspension",
                "churn_reason": None if new_status != "churned" else "Manual churn",
            },
        )

        logger.info(
            "Organization status updated",
            extra={"organization_id": str(org.id), "status": new_status},
        )
        return org

    async def list_organizations(
        self,
        *,
        page: int = 1,
        page_size: int = 20,
        status: str | None = None,
        parent_id: UUID | None = None,
    ) -> tuple[list[Organization], int]:
        """List organizations with optional filtering and pagination.

        Args:
            page: Page number (1-indexed).
            page_size: Items per page.
            status: Filter by status.
            parent_id: Filter by parent organization.

        Returns:
            Tuple of (organizations, total_count).
        """
        query = select(Organization)
        if status is not None:
            query = query.where(Organization.status == status)
        if parent_id is not None:
            query = query.where(Organization.parent_id == parent_id)
        query = query.order_by(Organization.created_at.desc())

        return await paginate_query(self.session, query, page=page, page_size=page_size)

    def _generate_slug(self, name: str, organization_id: UUID) -> str:
        """Generate a unique ltree-safe slug from org name + ID prefix.

        Args:
            name: Organization name.
            organization_id: Organization UUID.

        Returns:
            Slug string safe for ltree paths.
        """
        base = re.sub(pattern=r"[^a-z0-9]", repl="_", string=name.lower()).strip("_")
        if not base:
            base = "org"
        short_id = organization_id.hex[:8]
        return f"{base}_{short_id}"

    async def _build_path(self, slug: str, parent_id: UUID | None) -> tuple[str, int]:
        """Build ltree path and depth for an organization.

        Args:
            slug: The org slug.
            parent_id: Parent org ID (None for root).

        Returns:
            Tuple of (path, depth).
        """
        if parent_id is None:
            return slug, 0

        parent = await self.get_organization(parent_id)
        return f"{parent.path}.{slug}", parent.depth + 1

    async def _cascade_path_update(
        self,
        organization: Organization,
        old_path: Ltree | str,
        new_path: str,
    ) -> None:
        """Cascade path update to all descendants.

        Uses a bulk UPDATE with string replacement on the path column.

        Args:
            organization: The organization whose path changed.
            old_path: Previous path value.
            new_path: New path value.
        """
        old_path_string = str(old_path)
        if old_path_string == new_path:
            return

        await self.session.execute(
            update(Organization)
            .where(
                Organization.id != organization.id,
                cast(Organization.path, String).like(f"{old_path_string}.%"),
            )
            .values(
                path=func.replace(cast(Organization.path, String), old_path_string, new_path),
            )
        )

    def _validate_status_transition(self, current: str, new: str) -> None:
        """Validate that a status transition is allowed.

        Args:
            current: Current status.
            new: Target status.

        Raises:
            ValidationError: If transition is not allowed.
        """
        allowed = _VALID_TRANSITIONS.get(current, set())
        if new not in allowed:
            raise ValidationError(
                f"Cannot transition from '{current}' to '{new}'",
                error_code=ORG_INVALID_STATUS_TRANSITION,
                context={"current_status": current, "new_status": new},
            )

    async def _validate_no_active_children(self, organization_id: UUID) -> None:
        """Validate that an org has no active child organizations.

        Args:
            organization_id: The organization UUID.

        Raises:
            ConflictError: If active children exist.
        """
        result = await self.session.execute(
            select(func.count())
            .select_from(Organization)
            .where(
                Organization.parent_id == organization_id,
                Organization.is_active.is_(True),
            )
        )
        count = result.scalar_one()
        if count > 0:
            raise ConflictError(
                "Cannot change status: organization has active children",
                error_code=ORG_HAS_ACTIVE_CHILDREN,
                context={"organization_id": str(organization_id), "active_children": count},
            )

    async def _validate_unique_name(self, name: str) -> None:
        """Validate that no active organization has the same name.

        Args:
            name: Organization name to check.

        Raises:
            ConflictError: If an active organization with this name already exists.
        """
        result = await self.session.execute(
            select(func.count())
            .select_from(Organization)
            .where(Organization.name == name, Organization.is_active.is_(True))
        )
        if result.scalar_one() > 0:
            raise ConflictError(
                f"Organization with name '{name}' already exists",
                error_code=ORG_NAME_EXISTS,
            )
