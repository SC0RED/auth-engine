"""Tests for database base model and mixins."""

from src.core.database.base import Base, SoftDeleteMixin, TimestampMixin


class TestBase:
    """Tests for DeclarativeBase."""

    def test_base_has_metadata(self):
        assert Base.metadata is not None

    def test_base_has_registry(self):
        assert Base.registry is not None


class TestTimestampMixin:
    """Tests for TimestampMixin."""

    def test_mixin_defines_created_at(self):
        assert hasattr(TimestampMixin, "created_at")

    def test_mixin_defines_updated_at(self):
        assert hasattr(TimestampMixin, "updated_at")


class TestSoftDeleteMixin:
    """Tests for SoftDeleteMixin."""

    def _make_instance(self):
        """Create a SoftDeleteMixin instance with ORM defaults applied."""

        class FakeModel(SoftDeleteMixin):
            def __init__(self):
                self.status = "active"
                self.is_active = True

        return FakeModel()

    def test_default_status_is_active(self):
        """Test a new SoftDeleteMixin instance defaults to active."""
        instance = self._make_instance()

        assert instance.status == "active"
        assert instance.is_active is True

    def test_deactivate_sets_status_and_flag(self):
        """Test deactivate() sets both status and is_active."""
        instance = self._make_instance()
        instance.deactivate()

        assert instance.status == "deactivated"
        assert instance.is_active is False

    def test_deactivate_with_custom_status(self):
        """Test deactivate() accepts custom status string."""
        instance = self._make_instance()
        instance.deactivate(status="suspended")

        assert instance.status == "suspended"
        assert instance.is_active is False

    def test_reactivate_restores_active_state(self):
        """Test reactivate() restores both fields to active."""
        instance = self._make_instance()
        instance.deactivate(status="suspended")
        instance.reactivate()

        assert instance.status == "active"
        assert instance.is_active is True

    def test_deactivate_then_reactivate_cycle(self):
        """Test full deactivate/reactivate cycle."""
        instance = self._make_instance()

        # Active by default
        assert instance.is_active is True

        # Deactivate
        instance.deactivate(status="churned")
        assert instance.status == "churned"
        assert instance.is_active is False

        # Reactivate
        instance.reactivate()
        assert instance.status == "active"
        assert instance.is_active is True
