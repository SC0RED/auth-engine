"""Tests for pagination utility."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.core.utils.pagination import paginate_query


class TestPaginateQuery:
    """Tests for paginate_query function."""

    @pytest.mark.asyncio
    @patch("src.core.utils.pagination.select")
    async def test_returns_results_and_count(self, mock_select):
        mock_session = AsyncMock()

        mock_count_result = MagicMock()
        mock_count_result.scalar_one.return_value = 50

        mock_items_result = MagicMock()
        mock_scalars = MagicMock()
        mock_scalars.all.return_value = ["item1", "item2", "item3"]
        mock_items_result.scalars.return_value = mock_scalars

        mock_session.execute = AsyncMock(side_effect=[mock_count_result, mock_items_result])

        mock_query = MagicMock()

        items, total = await paginate_query(
            session=mock_session,
            query=mock_query,
            page=1,
            page_size=20,
        )

        assert items == ["item1", "item2", "item3"]
        assert total == 50

    @pytest.mark.asyncio
    @patch("src.core.utils.pagination.select")
    async def test_applies_correct_offset_for_page(self, mock_select):
        mock_session = AsyncMock()
        mock_count_result = MagicMock()
        mock_count_result.scalar_one.return_value = 100
        mock_items_result = MagicMock()
        mock_scalars = MagicMock()
        mock_scalars.all.return_value = []
        mock_items_result.scalars.return_value = mock_scalars
        mock_session.execute = AsyncMock(side_effect=[mock_count_result, mock_items_result])

        mock_query = MagicMock()

        await paginate_query(
            session=mock_session,
            query=mock_query,
            page=3,
            page_size=10,
        )

        mock_query.limit.assert_called_once_with(10)
        mock_query.limit.return_value.offset.assert_called_once_with(20)

    @pytest.mark.asyncio
    @patch("src.core.utils.pagination.select")
    async def test_default_pagination_values(self, mock_select):
        mock_session = AsyncMock()
        mock_count_result = MagicMock()
        mock_count_result.scalar_one.return_value = 0
        mock_items_result = MagicMock()
        mock_scalars = MagicMock()
        mock_scalars.all.return_value = []
        mock_items_result.scalars.return_value = mock_scalars
        mock_session.execute = AsyncMock(side_effect=[mock_count_result, mock_items_result])

        mock_query = MagicMock()

        items, total = await paginate_query(
            session=mock_session,
            query=mock_query,
        )

        assert items == []
        assert total == 0
        mock_query.limit.assert_called_once_with(20)
        mock_query.limit.return_value.offset.assert_called_once_with(0)
