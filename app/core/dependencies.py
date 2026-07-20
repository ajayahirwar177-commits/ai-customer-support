"""
Centralized dependency injection providers.

All injectable dependencies are re-exported here so routers have
a single import point. This makes swapping implementations for
testing trivial (just override the dependency in the test app).
"""

from app.core.database import get_db
from app.core.redis import get_redis
from app.core.qdrant import get_qdrant

__all__ = ["get_db", "get_redis", "get_qdrant"]
