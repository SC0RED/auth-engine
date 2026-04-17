"""Internal onboarding API endpoint.

POST endpoint for multi-step tenant provisioning.
Router prefix is /onboarding (main.py adds /internal/v1).
"""

from __future__ import annotations

import boto3
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.dependencies import get_current_user
from src.auth.models import UserClaims
from src.config import get_settings
from src.core.database.session import get_session
from src.core.middleware.permissions import check_requires_permission
from src.core.schemas.envelope import create_response
from src.exceptions import AuthorizationError
from src.logging import get_logger
from src.user_management.schemas.onboarding import OnboardingRequest, OnboardingResponse
from src.user_management.services.cognito_service import CognitoService
from src.user_management.services.facility_service import FacilityService
from src.user_management.services.local_auth_provider import LocalAuthProvider
from src.user_management.services.onboarding_service import OnboardingService
from src.user_management.services.organization_service import OrganizationService

logger = get_logger(__name__)

router = APIRouter(prefix="/onboarding", tags=["internal-onboarding"])


def _build_onboarding_service(session: AsyncSession) -> OnboardingService:
    """Build OnboardingService with configured auth provider."""
    settings = get_settings()
    if settings.auth_provider == "local":
        provider = LocalAuthProvider(session=session)
    else:
        provider = CognitoService(
            user_pool_id=settings.cognito_user_pool_id,
            client_id=settings.cognito_app_client_id,
        )
    org_service = OrganizationService(session=session)
    location_client = None if settings.auth_provider == "local" else boto3.client("location")
    facility_service = FacilityService(session=session, location_client=location_client)
    return OnboardingService(
        session=session,
        cognito=provider,
        organization_service=org_service,
        facility_service=facility_service,
    )


def _require_internal(user: UserClaims) -> None:
    """Validate that the user is an internal user."""
    if not user.is_internal:
        raise AuthorizationError("Internal access required")


@router.post("")
async def handle_onboard_tenant(
    body: OnboardingRequest,
    *,
    session: AsyncSession = Depends(get_session),
    user: UserClaims = Depends(get_current_user),
    _permission: None = Depends(
        check_requires_permission("internal_organizations", "create"),
    ),
) -> dict[str, object]:
    """Onboard a new tenant organization.

    Creates org, facility, roles, permissions, Cognito user, and DB user
    in a single transaction with rollback on failure.

    Args:
        body: Onboarding request data.
        session: Database session.
        user: Authenticated user claims.

    Returns:
        Success envelope with onboarding result.
    """
    _require_internal(user)
    service = _build_onboarding_service(session)
    result = await service.onboard_tenant(data=body, onboarded_by=user.user_id)
    return create_response(OnboardingResponse(**result).model_dump())
