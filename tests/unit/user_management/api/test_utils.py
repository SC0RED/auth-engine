"""Tests for user management API utilities."""

from __future__ import annotations

import pytest
from pydantic import BaseModel, ConfigDict

from src.user_management.api.utils import build_paginated_response


class SampleModel(BaseModel):
    """Sample model for testing with ORM mode."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class SampleItem:
    """Sample item simulating ORM model."""

    def __init__(self, id: int, name: str) -> None:
        """Initialize sample item."""
        self.id = id
        self.name = name


@pytest.fixture
def create_sample_items() -> list[SampleItem]:
    """Create sample items for testing."""
    return [
        SampleItem(id=1, name="Item 1"),
        SampleItem(id=2, name="Item 2"),
        SampleItem(id=3, name="Item 3"),
    ]


def test_build_paginated_response_returns_correct_structure(
    create_sample_items: list[SampleItem],
) -> None:
    """Test paginated response has correct structure."""
    result = build_paginated_response(
        items=create_sample_items,
        response_model=SampleModel,
        page=1,
        page_size=10,
        total_count=3,
    )

    assert "data" in result
    assert "items" in result["data"]
    assert "pagination" in result["data"]


def test_build_paginated_response_serializes_items_correctly(
    create_sample_items: list[SampleItem],
) -> None:
    """Test items are serialized using response model."""
    result = build_paginated_response(
        items=create_sample_items,
        response_model=SampleModel,
        page=1,
        page_size=10,
        total_count=3,
    )

    items = result["data"]["items"]
    assert len(items) == 3
    assert items[0] == {"id": 1, "name": "Item 1"}
    assert items[1] == {"id": 2, "name": "Item 2"}
    assert items[2] == {"id": 3, "name": "Item 3"}


def test_build_paginated_response_includes_pagination_metadata(
    create_sample_items: list[SampleItem],
) -> None:
    """Test pagination metadata is included."""
    result = build_paginated_response(
        items=create_sample_items,
        response_model=SampleModel,
        page=2,
        page_size=10,
        total_count=25,
    )

    pagination = result["data"]["pagination"]
    assert pagination["page"] == 2
    assert pagination["page_size"] == 10
    assert pagination["total_count"] == 25


def test_build_paginated_response_handles_empty_list() -> None:
    """Test response builder handles empty item list."""
    result = build_paginated_response(
        items=[],
        response_model=SampleModel,
        page=1,
        page_size=10,
        total_count=0,
    )

    assert result["data"]["items"] == []
    assert result["data"]["pagination"]["total_count"] == 0
