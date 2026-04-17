"""Utility modules for application services.

This package provides reusable utilities that can be used across any project:

- retry: Retry decorators with exponential backoff for transient failures
- cache: TTL-based caching decorator for expensive operations

Usage:
    from src.utils import create_retry_decorator, RetryConfig, create_ttl_cache

    # Retry with exponential backoff
    @create_retry_decorator()
    def call_external_api():
        return requests.get("https://api.example.com/data")

    # TTL-based caching (5 minute TTL)
    @create_ttl_cache(ttl_seconds=300)
    def fetch_user(user_id: str) -> dict:
        return database.get_user(user_id)
"""

from src.utils.cache import CachedCallable, CacheStats, create_ttl_cache
from src.utils.retry import (
    RetryConfig,
    RetryExhaustedError,
    create_retry_decorator,
    create_retry_for_exceptions,
)

__all__ = [
    "CacheStats",
    "CachedCallable",
    "RetryConfig",
    "RetryExhaustedError",
    "create_retry_decorator",
    "create_retry_for_exceptions",
    "create_ttl_cache",
]
