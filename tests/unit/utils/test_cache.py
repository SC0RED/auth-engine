"""Tests for TTL cache utilities."""

import time

from src.utils.cache import (
    CacheStats,
    TTLCache,
    create_ttl_cache,
)


class TestCacheStats:
    """Tests for CacheStats dataclass."""

    def test_default_values(self) -> None:
        """Test default statistics values."""
        stats = CacheStats()

        assert stats.hits == 0
        assert stats.misses == 0
        assert stats.expirations == 0
        assert stats.evictions == 0

    def test_hit_rate_empty(self) -> None:
        """Test hit rate with no activity."""
        stats = CacheStats()
        assert stats.hit_rate() == 0.0

    def test_hit_rate_all_hits(self) -> None:
        """Test hit rate with all hits."""
        stats = CacheStats(hits=10, misses=0)
        assert stats.hit_rate() == 1.0

    def test_hit_rate_all_misses(self) -> None:
        """Test hit rate with all misses."""
        stats = CacheStats(hits=0, misses=10)
        assert stats.hit_rate() == 0.0

    def test_hit_rate_mixed(self) -> None:
        """Test hit rate with mixed hits and misses."""
        stats = CacheStats(hits=3, misses=7)
        assert stats.hit_rate() == 0.3


class TestTTLCache:
    """Tests for TTLCache class."""

    def test_get_missing_key(self) -> None:
        """Test getting a missing key."""
        cache = TTLCache(ttl_seconds=60)
        found, value = cache.get("missing")

        assert found is False
        assert value is None
        assert cache.stats.misses == 1

    def test_set_and_get(self) -> None:
        """Test setting and getting a value."""
        cache = TTLCache(ttl_seconds=60)
        cache.set("key1", "value1")
        found, value = cache.get("key1")

        assert found is True
        assert value == "value1"
        assert cache.stats.hits == 1

    def test_expiration(self) -> None:
        """Test that entries expire after TTL."""
        cache = TTLCache(ttl_seconds=0.1)  # 100ms TTL
        cache.set("key", "value")

        # Should be found immediately
        found, _ = cache.get("key")
        assert found is True

        # Wait for expiration
        time.sleep(0.15)

        # Should be expired now
        found, value = cache.get("key")
        assert found is False
        assert value is None
        assert cache.stats.expirations == 1

    def test_max_size_eviction(self) -> None:
        """Test eviction when max size is reached."""
        cache = TTLCache(ttl_seconds=60, max_size=2)

        cache.set("key1", "value1")
        cache.set("key2", "value2")
        cache.set("key3", "value3")  # Should trigger eviction

        assert len(cache.cache) == 2
        assert cache.stats.evictions == 1

    def test_clear(self) -> None:
        """Test clearing the cache."""
        cache = TTLCache(ttl_seconds=60)
        cache.set("key1", "value1")
        cache.set("key2", "value2")

        cache.clear()

        assert len(cache.cache) == 0
        assert cache.stats.hits == 0
        assert cache.stats.misses == 0


class TestCreateTTLCache:
    """Tests for create_ttl_cache decorator."""

    def test_caches_function_result(self) -> None:
        """Test that function result is cached."""
        call_count = 0

        @create_ttl_cache(ttl_seconds=60)
        def expensive_function(key: str) -> str:
            nonlocal call_count
            call_count += 1
            return f"result-{key}"

        # First call
        result1 = expensive_function("test")
        assert result1 == "result-test"
        assert call_count == 1

        # Second call - should be cached
        result2 = expensive_function("test")
        assert result2 == "result-test"
        assert call_count == 1  # No additional call

    def test_different_args_different_cache(self) -> None:
        """Test that different arguments have separate cache entries."""
        call_count = 0

        @create_ttl_cache(ttl_seconds=60)
        def compute(value: int) -> int:
            nonlocal call_count
            call_count += 1
            return value * 2

        assert compute(5) == 10
        assert compute(10) == 20
        assert call_count == 2

        # Cached calls
        assert compute(5) == 10
        assert compute(10) == 20
        assert call_count == 2

    def test_cache_expiration(self) -> None:
        """Test that cache entries expire."""
        call_count = 0

        @create_ttl_cache(ttl_seconds=0.1)
        def get_data() -> str:
            nonlocal call_count
            call_count += 1
            return "data"

        get_data()
        assert call_count == 1

        get_data()  # Cached
        assert call_count == 1

        time.sleep(0.15)

        get_data()  # Expired, new call
        assert call_count == 2

    def test_clear_cache_method(self) -> None:
        """Test that clear_cache method works."""
        call_count = 0

        @create_ttl_cache(ttl_seconds=60)
        def get_value() -> str:
            nonlocal call_count
            call_count += 1
            return "value"

        get_value()
        assert call_count == 1

        get_value()  # Cached
        assert call_count == 1

        get_value.clear_cache()

        get_value()  # Cache cleared
        assert call_count == 2

    def test_cache_stats_method(self) -> None:
        """Test that cache_stats method works."""

        @create_ttl_cache(ttl_seconds=60)
        def get_item(item_id: str) -> dict:
            return {"id": item_id}

        get_item("1")  # Miss
        get_item("1")  # Hit
        get_item("2")  # Miss

        stats = get_item.cache_stats()

        assert stats.hits == 1
        assert stats.misses == 2

    def test_preserves_function_metadata(self) -> None:
        """Test that decorator preserves function name and docstring."""

        @create_ttl_cache(ttl_seconds=60)
        def my_function() -> str:
            """My docstring."""
            return "result"

        assert my_function.__name__ == "my_function"
        assert my_function.__doc__ == "My docstring."

    def test_handles_kwargs(self) -> None:
        """Test that kwargs are handled correctly."""
        call_count = 0

        @create_ttl_cache(ttl_seconds=60)
        def search(query: str, page: int = 1) -> dict:
            nonlocal call_count
            call_count += 1
            return {"query": query, "page": page}

        search("test", page=1)
        search("test", page=1)  # Same args - cached
        assert call_count == 1

        search("test", page=2)  # Different page
        assert call_count == 2

    def test_max_size_limit(self) -> None:
        """Test that max_size limits cache entries."""

        @create_ttl_cache(ttl_seconds=60, max_size=2)
        def get_user(user_id: str) -> dict:
            return {"id": user_id}

        get_user("1")
        get_user("2")
        get_user("3")  # Should evict oldest

        stats = get_user.cache_stats()
        assert stats.evictions == 1
