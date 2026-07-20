"""
Redis client factory and dependency.

Redis is used for:
1. Rate limiting (sliding window counters per user)
2. Token blacklisting (for JWT logout/revocation)
3. Caching (optional, for frequently accessed data)
"""

import redis.asyncio as aioredis

from app.core.config import get_settings

settings = get_settings()

# Global Redis connection pool — shared across the app
redis_pool: aioredis.Redis | None = None


async def init_redis() -> aioredis.Redis:
    """Initialize the Redis connection pool. Called during app startup."""
    global redis_pool
    redis_pool = aioredis.from_url(
        settings.redis_url,
        encoding="utf-8",
        decode_responses=True,
        max_connections=20,
    )
    return redis_pool


async def close_redis() -> None:
    """Close the Redis connection pool. Called during app shutdown."""
    global redis_pool
    if redis_pool:
        await redis_pool.close()
        redis_pool = None


async def get_redis() -> aioredis.Redis:
    """
    FastAPI dependency that provides the Redis client.

    Usage:
        @router.get("/cached")
        async def get_cached(redis: aioredis.Redis = Depends(get_redis)):
            ...
    """
    if redis_pool is None:
        raise RuntimeError("Redis not initialized. Call init_redis() first.")
    return redis_pool
