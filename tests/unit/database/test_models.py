"""Tests for database models module."""

from sqlalchemy.orm import DeclarativeBase

from src.database.models import Base, TimestampMixin


class TestBase:
    """Tests for Base declarative model."""

    def test_base_is_declarative_base(self) -> None:
        """Test Base inherits from DeclarativeBase."""
        assert issubclass(Base, DeclarativeBase)


class TestTimestampMixin:
    """Tests for TimestampMixin columns."""

    def test_created_at_column_defined(self) -> None:
        """Test TimestampMixin defines created_at mapped column."""
        assert hasattr(TimestampMixin, "created_at")

    def test_updated_at_column_defined(self) -> None:
        """Test TimestampMixin defines updated_at mapped column."""
        assert hasattr(TimestampMixin, "updated_at")

    def test_created_at_is_not_nullable(self) -> None:
        """Test created_at column is not nullable."""
        column = TimestampMixin.__dict__["created_at"].column
        assert column.nullable is False

    def test_updated_at_is_not_nullable(self) -> None:
        """Test updated_at column is not nullable."""
        column = TimestampMixin.__dict__["updated_at"].column
        assert column.nullable is False
