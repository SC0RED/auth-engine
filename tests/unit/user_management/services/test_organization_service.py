"""Tests for organization service."""

from __future__ import annotations

from collections.abc import Generator
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from src.exceptions import ConflictError, NotFoundError, ValidationError
from src.user_management.error_codes import (
    ORG_HAS_ACTIVE_CHILDREN,
    ORG_INVALID_STATUS_TRANSITION,
)
from src.user_management.schemas.organization import (
    OrganizationCreate,
    OrganizationUpdate,
)
from src.user_management.services.organization_service import OrganizationService


@pytest.fixture(autouse=True)
def _mock_event_publisher() -> Generator[MagicMock, None, None]:
    with patch("src.user_management.services.organization_service.publish_event") as mock:
        yield mock


def _make_org(
    *,
    name: str = "Test Org",
    status: str = "active",
    is_active: bool = True,
    depth: int = 0,
    parent_id=None,
) -> MagicMock:
    """Build a mock Organization model."""
    mock_org = MagicMock()
    mock_org.id = uuid4()
    mock_org.name = name
    mock_org.path = f"test_org_{mock_org.id.hex[:8]}"
    mock_org.depth = depth
    mock_org.status = status
    mock_org.is_active = is_active
    mock_org.parent_id = parent_id
    mock_org.organization_type_id = uuid4()
    mock_org.tenant_type = "SINGLE_FACILITY"
    mock_org.subscription_tier = "STARTER"
    mock_org.primary_contact_email = "admin@test.com"
    mock_org.created_at = MagicMock()
    return mock_org


def _make_session(org=None) -> AsyncMock:
    """Build a mock async session."""
    session = AsyncMock()
    session.add = MagicMock()
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = org
    session.execute = AsyncMock(return_value=mock_result)
    return session


def _make_create_data(*, parent_id=None) -> OrganizationCreate:
    """Build an OrganizationCreate schema."""
    return OrganizationCreate(
        name="Test Org",
        organization_type_id=uuid4(),
        tenant_type="SINGLE_FACILITY",
        parent_id=parent_id,
        subscription_tier="STARTER",
        primary_contact_email="admin@test.com",
    )


class TestCreateOrganization:
    """Tests for create_organization method."""

    @pytest.mark.asyncio
    async def test_create_organization_root_sets_path_and_depth_zero(
        self, _mock_event_publisher
    ) -> None:
        org_id = uuid4()
        session = AsyncMock()

        # First call: _validate_unique_name (count query → 0)
        count_result = MagicMock()
        count_result.scalar_one.return_value = 0
        session.execute = AsyncMock(return_value=count_result)

        def add_side_effect(obj) -> None:
            obj.id = org_id

        session.add = MagicMock(side_effect=add_side_effect)
        service = OrganizationService(session=session)
        data = _make_create_data()

        result = await service.create_organization(data)

        session.add.assert_called_once()
        assert session.flush.await_count >= 2
        assert result.depth == 0
        assert result.path == f"test_org_{org_id.hex[:8]}"
        _mock_event_publisher.assert_called_once_with(
            "TenantCreated",
            {
                "organization_id": str(result.id),
                "name": result.name,
                "status": result.status,
                "organization_type_id": (
                    str(result.organization_type_id) if result.organization_type_id else None
                ),
                "subscription_tier": result.subscription_tier,
                "primary_contact_email": result.primary_contact_email,
            },
        )

    @pytest.mark.asyncio
    async def test_create_organization_child_sets_parent_path_and_incremented_depth(
        self,
    ) -> None:
        parent = _make_org(name="Parent Org", depth=0)
        org_id = uuid4()
        session = AsyncMock()
        call_count = [0]

        def execute_side_effect(*args, **kwargs):
            call_count[0] += 1
            mock_result = MagicMock()
            if call_count[0] == 1:
                # First call: _validate_unique_name (count → 0)
                mock_result.scalar_one.return_value = 0
            else:
                # Second call: get_organization(parent_id) in _build_path
                mock_result.scalar_one_or_none.return_value = parent
            return mock_result

        session.execute = AsyncMock(side_effect=execute_side_effect)

        def add_side_effect(obj) -> None:
            obj.id = org_id

        session.add = MagicMock(side_effect=add_side_effect)
        service = OrganizationService(session=session)
        data = _make_create_data(parent_id=parent.id)

        result = await service.create_organization(data)

        assert result.depth == 1
        assert parent.path in result.path

    @pytest.mark.asyncio
    async def test_create_organization_invalid_parent_raises_not_found_error(
        self,
    ) -> None:
        org_id = uuid4()
        session = AsyncMock()
        call_count = [0]

        def execute_side_effect(*args, **kwargs):
            call_count[0] += 1
            mock_result = MagicMock()
            if call_count[0] == 1:
                # First call: _validate_unique_name (count → 0)
                mock_result.scalar_one.return_value = 0
            else:
                # Second call: get_organization(parent_id) → None (not found)
                mock_result.scalar_one_or_none.return_value = None
            return mock_result

        session.execute = AsyncMock(side_effect=execute_side_effect)

        def add_side_effect(obj) -> None:
            obj.id = org_id

        session.add = MagicMock(side_effect=add_side_effect)
        service = OrganizationService(session=session)
        data = _make_create_data(parent_id=uuid4())

        with pytest.raises(NotFoundError, match="Organization"):
            await service.create_organization(data)


class TestGetOrganization:
    """Tests for get_organization method."""

    @pytest.mark.asyncio
    async def test_get_organization_existing_returns_organization(self) -> None:
        org = _make_org()
        session = _make_session(org)
        service = OrganizationService(session=session)

        result = await service.get_organization(org.id)

        assert result == org

    @pytest.mark.asyncio
    async def test_get_organization_not_found_raises_not_found_error(self) -> None:
        session = _make_session(None)
        service = OrganizationService(session=session)

        with pytest.raises(NotFoundError, match="Organization"):
            await service.get_organization(uuid4())


class TestUpdateOrganization:
    """Tests for update_organization method."""

    @pytest.mark.asyncio
    async def test_update_organization_name_change_cascades_path(self) -> None:
        org = _make_org(name="Old Name")
        session = _make_session(org)
        service = OrganizationService(session=session)
        data = OrganizationUpdate(name="New Name")

        result = await service.update_organization(org.id, data)

        assert result.name == "New Name"
        assert session.flush.await_count >= 1

    @pytest.mark.asyncio
    async def test_update_root_org_name_refreshes_after_update(self) -> None:
        org = _make_org(name="Old Name")
        org.parent_id = None
        session = _make_session(org)
        service = OrganizationService(session=session)
        data = OrganizationUpdate(name="New Name")

        await service.update_organization(org.id, data)

        session.refresh.assert_awaited_once_with(org)

    @pytest.mark.asyncio
    async def test_update_child_org_name_uses_explicit_str_on_parent_path(self) -> None:
        parent = _make_org(name="Parent Org", depth=0)
        org = _make_org(name="Old Name", parent_id=parent.id, depth=1)

        call_count = 0
        org_result = MagicMock()
        org_result.scalar_one_or_none.return_value = org
        parent_result = MagicMock()
        parent_result.scalar_one_or_none.return_value = parent

        async def execute_side_effect(*args, **kwargs) -> None:
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return org_result
            if call_count == 2:
                return parent_result
            return MagicMock()

        session = AsyncMock()
        session.add = MagicMock()
        session.execute = AsyncMock(side_effect=execute_side_effect)
        service = OrganizationService(session=session)
        data = OrganizationUpdate(name="New Name")

        await service.update_organization(org.id, data)

        session.refresh.assert_awaited_once_with(org)


class TestUpdateStatus:
    """Tests for update_status method."""

    @pytest.mark.asyncio
    async def test_update_status_suspend_active_publishes_tenant_suspended(
        self, _mock_event_publisher
    ) -> None:
        org = _make_org(status="active")
        session = _make_session(org)

        count_result = MagicMock()
        count_result.scalar_one.return_value = 0

        call_count = 0
        org_result = MagicMock()
        org_result.scalar_one_or_none.return_value = org

        async def execute_side_effect(*args, **kwargs) -> None:
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return org_result
            return count_result

        session.execute = AsyncMock(side_effect=execute_side_effect)
        service = OrganizationService(session=session)

        result = await service.update_status(org.id, "suspended")

        assert result.status == "suspended"
        assert result.is_active is False
        _mock_event_publisher.assert_called_with(
            "TenantSuspended",
            {
                "organization_id": str(org.id),
                "email": org.primary_contact_email,
                "name": org.name,
                "status": "suspended",
                "suspension_reason": "Manual suspension",
                "churn_reason": None,
            },
        )

    @pytest.mark.asyncio
    async def test_update_status_reactivate_suspended_publishes_tenant_reactivated(
        self, _mock_event_publisher
    ) -> None:
        org = _make_org(status="suspended", is_active=False)
        session = _make_session(org)
        service = OrganizationService(session=session)

        result = await service.update_status(org.id, "active")

        assert result.status == "active"
        assert result.is_active is True
        _mock_event_publisher.assert_called_with(
            "TenantReactivated",
            {
                "organization_id": str(org.id),
                "email": org.primary_contact_email,
                "name": org.name,
                "status": "active",
                "suspension_reason": None,
                "churn_reason": None,
            },
        )

    @pytest.mark.asyncio
    async def test_update_status_churn_from_active_raises_validation_error(
        self,
    ) -> None:
        org = _make_org(status="active")
        session = _make_session(org)
        service = OrganizationService(session=session)

        with pytest.raises(ValidationError) as exc_info:
            await service.update_status(org.id, "churned")

        assert exc_info.value.error_code == ORG_INVALID_STATUS_TRANSITION


class TestListOrganizations:
    """Tests for list_organizations method."""

    @pytest.mark.asyncio
    async def test_list_organizations_returns_paginated_results(self) -> None:
        orgs = [_make_org(name=f"Org {i}") for i in range(3)]
        session = AsyncMock()

        with patch(
            "src.user_management.services.organization_service.paginate_query",
            new_callable=AsyncMock,
        ) as mock_paginate:
            mock_paginate.return_value = (orgs, 3)
            service = OrganizationService(session=session)

            result_orgs, total = await service.list_organizations(page=1, page_size=20)

        assert result_orgs == orgs
        assert total == 3
        mock_paginate.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_list_organizations_with_status_filter(self) -> None:
        orgs = [_make_org(status="active")]
        session = AsyncMock()

        with patch(
            "src.user_management.services.organization_service.paginate_query",
            new_callable=AsyncMock,
        ) as mock_paginate:
            mock_paginate.return_value = (orgs, 1)
            service = OrganizationService(session=session)

            result_orgs, total = await service.list_organizations(
                page=1, page_size=20, status="active"
            )

        assert result_orgs == orgs
        assert total == 1

    @pytest.mark.asyncio
    async def test_list_organizations_with_parent_id_filter(self) -> None:
        parent_id = uuid4()
        orgs = [_make_org(parent_id=parent_id)]
        session = AsyncMock()

        with patch(
            "src.user_management.services.organization_service.paginate_query",
            new_callable=AsyncMock,
        ) as mock_paginate:
            mock_paginate.return_value = (orgs, 1)
            service = OrganizationService(session=session)

            result_orgs, total = await service.list_organizations(
                page=1, page_size=20, parent_id=parent_id
            )

        assert result_orgs == orgs
        assert total == 1


class TestUpdateOrganizationNameWithParent:
    """Tests for name change with parent organization."""

    @pytest.mark.asyncio
    async def test_update_name_with_parent_builds_composite_path(self) -> None:
        parent = _make_org(name="Parent Org", depth=0)
        org = _make_org(name="Old Name", parent_id=parent.id, depth=1)

        call_count = 0
        org_result = MagicMock()
        org_result.scalar_one_or_none.return_value = org
        parent_result = MagicMock()
        parent_result.scalar_one_or_none.return_value = parent

        async def execute_side_effect(*args, **kwargs) -> None:
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return org_result
            if call_count == 2:
                return parent_result
            return MagicMock()

        session = AsyncMock()
        session.add = MagicMock()
        session.execute = AsyncMock(side_effect=execute_side_effect)
        service = OrganizationService(session=session)
        data = OrganizationUpdate(name="New Name")

        result = await service.update_organization(org.id, data)

        assert result.name == "New Name"
        assert parent.path in result.path


class TestGenerateSlug:
    """Tests for _generate_slug method."""

    def test_generate_slug_non_alphanumeric_name_uses_fallback(self) -> None:
        session = AsyncMock()
        service = OrganizationService(session=session)
        org_id = uuid4()

        slug = service._generate_slug("!!!@@@", org_id)

        assert slug.startswith("org_")
        assert org_id.hex[:8] in slug


class TestValidateNoActiveChildren:
    """Tests for _validate_no_active_children method."""

    @pytest.mark.asyncio
    async def test_active_children_exist_raises_conflict_error(self) -> None:
        org_id = uuid4()
        session = AsyncMock()
        count_result = MagicMock()
        count_result.scalar_one.return_value = 2
        session.execute = AsyncMock(return_value=count_result)

        service = OrganizationService(session=session)

        with pytest.raises(ConflictError) as exc_info:
            await service._validate_no_active_children(org_id)

        assert exc_info.value.error_code == ORG_HAS_ACTIVE_CHILDREN


class TestCascadePathUpdate:
    """Tests for _cascade_path_update method."""

    @pytest.mark.asyncio
    async def test_cascade_path_same_old_new_skips_update(self) -> None:
        session = AsyncMock()
        service = OrganizationService(session=session)
        org = _make_org()

        await service._cascade_path_update(org, "same_path", "same_path")

        session.execute.assert_not_awaited()


class TestSuspendWithActiveChildren:
    """Tests for suspending org with active children."""

    @pytest.mark.asyncio
    async def test_suspend_with_active_children_raises_conflict_error(
        self,
    ) -> None:
        org = _make_org(status="active")
        org_id = org.id

        org_result = MagicMock()
        org_result.scalar_one_or_none.return_value = org
        count_result = MagicMock()
        count_result.scalar_one.return_value = 3

        call_count = 0

        async def execute_side_effect(*args, **kwargs) -> None:
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return org_result
            return count_result

        session = AsyncMock()
        session.add = MagicMock()
        session.execute = AsyncMock(side_effect=execute_side_effect)

        service = OrganizationService(session=session)

        with pytest.raises(ConflictError) as exc_info:
            await service.update_status(org_id, "suspended")

        assert exc_info.value.error_code == ORG_HAS_ACTIVE_CHILDREN
