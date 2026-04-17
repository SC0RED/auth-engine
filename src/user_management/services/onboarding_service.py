"""Onboarding service for multi-step tenant provisioning.

Orchestrates org creation, facility creation, role setup, permission
assignment, Cognito user creation, and DB user creation with rollback.
"""

from __future__ import annotations

import secrets
import string
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import get_settings
from src.core.events.publisher import publish_event
from src.exceptions import ExternalServiceError
from src.logging import get_logger
from src.user_management.events import catalog
from src.user_management.services.local_auth_provider import get_pending_password_hash
from src.user_management.models.role import Role
from src.user_management.models.role_permission import RolePermission
from src.user_management.models.screen import Screen
from src.user_management.models.user import User
from src.user_management.schemas.facility import FacilityCreate
from src.user_management.schemas.onboarding import OnboardingRequest
from src.user_management.schemas.organization import OrganizationCreate
from src.user_management.services.cognito_service import CognitoService
from src.user_management.services.facility_service import FacilityService
from src.user_management.services.organization_service import OrganizationService

logger = get_logger(__name__)

_PASSWORD_LENGTH = 16
_PASSWORD_ALPHABET = string.ascii_letters + string.digits + "!@#$%^&*"


class OnboardingService:
    """Multi-step tenant onboarding with rollback."""

    def __init__(
        self,
        *,
        session: AsyncSession,
        cognito: CognitoService,
        organization_service: OrganizationService,
        facility_service: FacilityService,
    ) -> None:
        self.session = session
        self.cognito = cognito
        self.organization_service = organization_service
        self.facility_service = facility_service

    async def onboard_tenant(
        self,
        data: OnboardingRequest,
        onboarded_by: UUID | None = None,
    ) -> dict[str, UUID]:
        """Provision a new tenant: org, facility, roles, permissions, user.

        Steps:
        1. Create organization
        2. Create facility + geocode
        3. Create system roles (TENANT_ADMIN + VIEWER)
        4. Assign role permissions
        5. Create Cognito user
        6. Create DB user
        7. Publish TenantOnboarded event

        If step 5+ fails, cleans up Cognito user (best-effort).

        Args:
            data: Onboarding request data.
            onboarded_by: Internal user who triggered onboarding.

        Returns:
            Dict with organization_id, facility_id, admin_user_id,
            admin_role_id, viewer_role_id.
        """
        # Step 1: Create organization
        org = await self.organization_service.create_organization(
            OrganizationCreate(
                name=data.organization_name,
                organization_type_id=data.organization_type_id,
                tenant_type=data.tenant_type,
                subscription_tier=data.subscription_tier,
                primary_contact_email=data.admin_email,
                contract_start=data.contract_start,
                contract_end=data.contract_end,
                settings=data.settings,
            )
        )
        if onboarded_by:
            org.onboarded_by = onboarded_by
            org.onboarded_at = datetime.now(UTC)

        # Step 2: Create facility
        facility = await self.facility_service.create_facility(
            FacilityCreate(
                name=data.facility_name,
                organization_id=org.id,
                facility_type=data.facility_type,
                address_line_1=data.address_line_1,
                address_line_2=data.address_line_2,
                city=data.city,
                state_province=data.state_province,
                postal_code=data.postal_code,
                country=data.country,
            )
        )

        # Step 3: Create system roles
        admin_role, viewer_role = await self._create_system_roles(org.id)

        # Step 4: Assign permissions
        await self._assign_role_permissions(admin_role, full_access=True)
        await self._assign_role_permissions(viewer_role, full_access=False)

        # Step 5 + 6: Create Cognito user + DB user (with rollback)
        temporary_password = self._generate_temporary_password()
        cognito_sub: str | None = None
        try:
            cognito_sub = await self._create_cognito_user(
                username=data.admin_username,
                email=data.admin_email,
                temporary_password=temporary_password,
            )
            admin_user = await self._create_admin_user(
                data=data,
                org_id=org.id,
                role_id=admin_role.id,
                cognito_sub=cognito_sub,
                facility_id=facility.id,
            )
        except (ExternalServiceError, RuntimeError, OSError):
            if cognito_sub is not None:
                await self._delete_cognito_user(data.admin_email)
            raise

        await self.session.flush()

        # Step 7: Publish event
        publish_event(
            catalog.TENANT_ONBOARDED,
            {
                "organization_id": str(org.id),
                "facility_id": str(facility.id),
                "admin_user_id": str(admin_user.id),
                "email": data.admin_email,
            },
        )

        logger.info(
            "Tenant onboarded",
            extra={
                "organization_id": str(org.id),
                "facility_id": str(facility.id),
                "admin_user_id": str(admin_user.id),
            },
        )

        return {
            "organization_id": org.id,
            "facility_id": facility.id,
            "admin_user_id": admin_user.id,
            "admin_role_id": admin_role.id,
            "viewer_role_id": viewer_role.id,
        }

    async def _create_system_roles(self, organization_id: UUID) -> tuple[Role, Role]:
        """Create TENANT_ADMIN and VIEWER system roles.

        Args:
            organization_id: The organization UUID.

        Returns:
            Tuple of (admin_role, viewer_role).
        """
        admin_role = Role(
            name="TENANT_ADMIN",
            description="Full administrative access",
            organization_id=organization_id,
            is_system_role=True,
            status="active",
            is_active=True,
        )
        viewer_role = Role(
            name="VIEWER",
            description="Read-only access",
            organization_id=organization_id,
            is_system_role=True,
            status="active",
            is_active=True,
        )
        self.session.add(admin_role)
        self.session.add(viewer_role)
        await self.session.flush()
        return admin_role, viewer_role

    async def _assign_role_permissions(self, role: Role, *, full_access: bool) -> None:
        """Assign screen permissions to a role.

        Args:
            role: The role to assign permissions to.
            full_access: If True, grants all CRUD. If False, view only.
        """
        result = await self.session.execute(
            select(Screen).where(
                Screen.is_active.is_(True),
                Screen.is_internal.is_(False),
            )
        )
        screens = result.scalars().all()

        for screen in screens:
            perm = RolePermission(
                role_id=role.id,
                screen_id=screen.id,
                can_view=True,
                can_create=full_access,
                can_edit=full_access,
                can_delete=full_access,
            )
            self.session.add(perm)

        await self.session.flush()

    async def _create_cognito_user(
        self,
        *,
        username: str,
        email: str,
        temporary_password: str,
    ) -> str:
        """Create a Cognito user and return the sub.

        Args:
            username: Cognito username.
            email: User email.
            temporary_password: Temporary password.

        Returns:
            Cognito user sub identifier.
        """
        result = await self.cognito.admin_create_user(
            username=username,
            email=email,
            temporary_password=temporary_password,
        )
        user_attrs = result["User"]["Attributes"]
        for attr in user_attrs:
            if attr["Name"] == "sub":
                return attr["Value"]
        return username

    async def _delete_cognito_user(self, username: str) -> None:
        """Best-effort cleanup of Cognito user.

        Args:
            username: Cognito username to delete.
        """
        try:
            await self.cognito.admin_delete_user(username)
        except (ExternalServiceError, RuntimeError, OSError):
            logger.exception(
                "Failed to clean up Cognito user during rollback",
                extra={"username": username},
            )
            raise

    async def _create_admin_user(
        self,
        *,
        data: OnboardingRequest,
        org_id: UUID,
        role_id: UUID,
        cognito_sub: str,
        facility_id: UUID,
    ) -> User:
        """Create the initial admin user in the database.

        Args:
            data: Onboarding request data.
            org_id: Organization UUID.
            role_id: Admin role UUID.
            cognito_sub: Cognito user identifier.
            facility_id: Default facility UUID.

        Returns:
            The created user.
        """
        user = User(
            username=data.admin_username,
            email=data.admin_email,
            name=data.admin_name,
            cognito_sub=cognito_sub,
            organization_id=org_id,
            role_id=role_id,
            facility_access=None,
            status="active",
            is_active=True,
            is_default_admin=True,
            force_password_change=True,
        )

        # In local auth mode, set the password hash from the provider
        if get_settings().auth_provider == "local":
            pending_hash = get_pending_password_hash(data.admin_email)
            if pending_hash:
                user.password_hash = pending_hash

        self.session.add(user)
        await self.session.flush()
        return user

    def _generate_temporary_password(self) -> str:
        """Generate a secure temporary password meeting Cognito policy.

        Guarantees at least one lowercase, uppercase, digit, and special character.

        Returns:
            A random password string.
        """
        required = [
            secrets.choice(string.ascii_lowercase),
            secrets.choice(string.ascii_uppercase),
            secrets.choice(string.digits),
            secrets.choice("!@#$%^&*"),
        ]
        remaining = [
            secrets.choice(_PASSWORD_ALPHABET) for _ in range(_PASSWORD_LENGTH - len(required))
        ]
        password_chars = required + remaining
        secrets.SystemRandom().shuffle(password_chars)
        return "".join(password_chars)
