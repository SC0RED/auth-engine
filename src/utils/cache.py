"""TTL-based caching utilities.

This module provides a decorator for caching function results with
time-to-live (TTL) expiration. Unlike functools.lru_cache, this
implementation supports automatic expiration of cached entries.

Design Patterns:
    - Decorator Pattern: Wraps functions with caching behavior
    - Strategy Pattern: Configurable TTL per function

Usage:
    from src.utils.cache import create_ttl_cache

    # Cache for 5 minutes
    @create_ttl_cache(ttl_seconds=300)
    def fetch_user(user_id: str) -> dict:
        return database.get_user(user_id)

    # Cache for 1 hour with max size
    @create_ttl_cache(ttl_seconds=3600, max_size=1000)
    def fetch_config(key: str) -> str:
        return config_service.get(key)

Thread Safety:
    The cache is thread-safe and can be used in multi-threaded environments.
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field
from functools import update_wrapper
from typing import TYPE_CHECKING, Any, Generic, ParamSpec, TypeVar

if TYPE_CHECKING:
    from collections.abc import Callable

# Type variables for generic decorator
P = ParamSpec("P")
T = TypeVar("T")

# Module logger
logger = logging.getLogger(__name__)


@dataclass
class CacheEntry:
    """A single cached value with expiration time.

    Attributes:
        value: The cached value.
        expires_at: Unix timestamp when entry expires.
    """

    value: Any
    expires_at: float


@dataclass
class CacheStats:
    """Statistics for cache performance monitoring.

    Attributes:
        hits: Number of cache hits.
        misses: Number of cache misses.
        expirations: Number of entries that expired.
        evictions: Number of entries evicted due to max_size.
    """

    hits: int = 0
    misses: int = 0
    expirations: int = 0
    evictions: int = 0

    def hit_rate(self) -> float:
        """Calculate cache hit rate.

        Returns:
            Hit rate as a percentage (0.0 to 1.0).
        """
        total = self.hits + self.misses
        if total == 0:
            return 0.0
        return self.hits / total


def _cache_dict_factory() -> dict[str, CacheEntry]:
    """Factory for empty cache dictionary (satisfies pyright strict mode)."""
    return {}


@dataclass
class TTLCache:
    """Thread-safe TTL cache implementation.

    Attributes:
        ttl_seconds: Time-to-live for cache entries.
        max_size: Maximum number of entries (0 = unlimited).
        cache: Internal cache storage.
        stats: Cache statistics.
    """

    ttl_seconds: float
    max_size: int = 0
    cache: dict[str, CacheEntry] = field(default_factory=_cache_dict_factory)
    stats: CacheStats = field(default_factory=CacheStats)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def get(self, key: str) -> tuple[bool, Any]:
        """Get value from cache.

        Args:
            key: Cache key.

        Returns:
            Tuple of (found, value). If found is False, value is None.
        """
        with self._lock:
            entry = self.cache.get(key)

            if entry is None:
                self.stats.misses += 1
                return False, None

            # Check if expired
            if time.time() > entry.expires_at:
                del self.cache[key]
                self.stats.expirations += 1
                self.stats.misses += 1
                return False, None

            self.stats.hits += 1
            return True, entry.value

    def set(self, key: str, value: Any) -> None:
        """Set value in cache.

        Args:
            key: Cache key.
            value: Value to cache.
        """
        with self._lock:
            # Evict oldest entries if at max size
            if self.max_size > 0 and len(self.cache) >= self.max_size:
                self._evict_oldest()

            self.cache[key] = CacheEntry(
                value=value,
                expires_at=time.time() + self.ttl_seconds,
            )

    def clear(self) -> None:
        """Clear all cache entries."""
        with self._lock:
            self.cache.clear()
            self.stats = CacheStats()

    def _evict_oldest(self) -> None:
        """Evict the oldest entry from the cache."""
        if not self.cache:
            return

        # Find entry with earliest expiration
        oldest_key = min(self.cache.keys(), key=lambda k: self.cache[k].expires_at)
        del self.cache[oldest_key]
        self.stats.evictions += 1


class CachedCallable(Generic[P, T]):
    """Wrapper that makes a cached function callable with cache control methods.

    This class wraps a function to provide caching behavior and exposes
    clear_cache() and cache_stats() methods for cache management.
    """

    def __init__(self, func: Callable[P, T], cache: TTLCache) -> None:
        """Initialize the cached callable.

        Args:
            func: The function to wrap with caching.
            cache: The TTLCache instance to use for caching.
        """
        self._func = func
        self._cache = cache
        # Copy function metadata (name, docstring, etc.)
        update_wrapper(self, func)

    def __call__(self, *args: P.args, **kwargs: P.kwargs) -> T:
        """Execute the function with caching.

        Args:
            *args: Positional arguments to pass to the wrapped function.
            **kwargs: Keyword arguments to pass to the wrapped function.

        Returns:
            The cached or freshly computed result.
        """
        key = _create_cache_key(args, kwargs)

        found, value = self._cache.get(key)
        if found:
            logger.debug(
                "Cache hit",
                extra={"extra_fields": {"function": self._func.__name__, "key": key}},
            )
            return value

        result = self._func(*args, **kwargs)
        self._cache.set(key, result)

        logger.debug(
            "Cache miss",
            extra={"extra_fields": {"function": self._func.__name__, "key": key}},
        )

        return result

    def clear_cache(self) -> None:
        """Clear all cached entries."""
        self._cache.clear()

    def cache_stats(self) -> CacheStats:
        """Get cache statistics.

        Returns:
            CacheStats instance with hit/miss/expiration/eviction counts.
        """
        return self._cache.stats


def create_ttl_cache(
    ttl_seconds: float = 300,
    *,
    max_size: int = 0,
) -> Callable[[Callable[P, T]], CachedCallable[P, T]]:
    """Create a decorator that caches function results with TTL expiration.

    Args:
        ttl_seconds: Time-to-live for cached values in seconds (default: 5 minutes).
        max_size: Maximum cache entries (0 = unlimited, default: 0).

    Returns:
        Decorator function that adds caching to the wrapped function.

    Example:
        @create_ttl_cache(ttl_seconds=60)
        def fetch_data(key: str) -> dict:
            return expensive_operation(key)

        # First call: executes function
        result = fetch_data("key1")

        # Second call within 60s: returns cached value
        result = fetch_data("key1")

        # Access cache statistics
        print(fetch_data.cache_stats())  # CacheStats(hits=1, misses=1, ...)

        # Clear cache
        fetch_data.clear_cache()
    """

    def build_cache_wrapper(func: Callable[P, T]) -> CachedCallable[P, T]:
        cache = TTLCache(ttl_seconds=ttl_seconds, max_size=max_size)
        return CachedCallable(func, cache)

    return build_cache_wrapper


def _create_cache_key(
    args: tuple[Any, ...],
    kwargs: dict[str, Any],
) -> str:
    """Create a cache key from function arguments.

    Args:
        args: Positional arguments.
        kwargs: Keyword arguments.

    Returns:
        String cache key.
    """
    # Convert args and sorted kwargs to a string key
    key_parts = [repr(arg) for arg in args]
    key_parts.extend(f"{k}={v!r}" for k, v in sorted(kwargs.items()))
    return ":".join(key_parts)
