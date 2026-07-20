"""
Health check endpoint.

Verifies connectivity to all infrastructure services (DB, Redis, Qdrant).
This is the first endpoint we build to validate the scaffold works.
"""

import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

import redis.asyncio as aioredis
from qdrant_client import QdrantClient

from app.core.dependencies import get_db, get_redis, get_qdrant

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


@router.get("/health")
async def health_check(
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
    qdrant: QdrantClient = Depends(get_qdrant),
) -> dict:
    """
    Check the health of all infrastructure services.

    Returns the status of each service and the current server time.
    Any service failure returns status="degraded" with error details.
    """
    status = {
        "status": "healthy",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "services": {},
    }

    # ── Check PostgreSQL ────────────────────────────────────────────
    try:
        result = await db.execute(text("SELECT 1"))
        result.scalar()
        status["services"]["database"] = "healthy"
    except Exception as e:
        logger.error(f"Database health check failed: {e}")
        status["services"]["database"] = f"unhealthy: {str(e)}"
        status["status"] = "degraded"

    # ── Check Redis ─────────────────────────────────────────────────
    try:
        await redis.ping()
        status["services"]["redis"] = "healthy"
    except Exception as e:
        logger.error(f"Redis health check failed: {e}")
        status["services"]["redis"] = f"unhealthy: {str(e)}"
        status["status"] = "degraded"

    # ── Check Qdrant ────────────────────────────────────────────────
    try:
        # get_collections() is a lightweight call to verify Qdrant is up
        qdrant.get_collections()
        status["services"]["qdrant"] = "healthy"
    except Exception as e:
        logger.error(f"Qdrant health check failed: {e}")
        status["services"]["qdrant"] = f"unhealthy: {str(e)}"
        status["status"] = "degraded"

    return status
