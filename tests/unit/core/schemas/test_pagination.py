"""Tests for pagination schemas."""

import pytest

from src.core.schemas.pagination import PaginationMeta, PaginationParams


class TestPaginationParams:
    """Tests for PaginationParams schema."""

    def test_default_values(self):
        params = PaginationParams()

        assert params.page == 1
        assert params.page_size == 20

    def test_custom_values(self):
        params = PaginationParams(page=3, page_size=50)

        assert params.page == 3
        assert params.page_size == 50

    def test_offset_calculation_first_page(self):
        params = PaginationParams(page=1, page_size=20)

        assert params.offset == 0

    def test_offset_calculation_second_page(self):
        params = PaginationParams(page=2, page_size=20)

        assert params.offset == 20

    def test_offset_calculation_custom(self):
        params = PaginationParams(page=5, page_size=10)

        assert params.offset == 40

    def test_page_minimum_validation(self):
        with pytest.raises(ValueError):
            PaginationParams(page=0)

    def test_page_size_minimum_validation(self):
        with pytest.raises(ValueError):
            PaginationParams(page_size=0)

    def test_page_size_maximum_validation(self):
        with pytest.raises(ValueError):
            PaginationParams(page_size=101)


class TestPaginationMeta:
    """Tests for PaginationMeta schema."""

    def test_creates_meta(self):
        meta = PaginationMeta(page=1, page_size=20, total_count=142)

        assert meta.page == 1
        assert meta.page_size == 20
        assert meta.total_count == 142

    def test_serializes_to_dict(self):
        meta = PaginationMeta(page=2, page_size=10, total_count=50)
        result = meta.model_dump()

        assert result["page"] == 2
        assert result["page_size"] == 10
        assert result["total_count"] == 50
