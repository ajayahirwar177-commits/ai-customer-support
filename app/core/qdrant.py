"""
Qdrant vector database client factory and dependency.

Qdrant stores document chunks as vectors for hybrid search:
- Dense vectors: semantic similarity (via Groq embeddings)
- Sparse vectors: keyword matching (BM25-style)
Both are queried simultaneously and fused via Reciprocal Rank Fusion (RRF).
"""

from qdrant_client import QdrantClient

from app.core.config import get_settings

settings = get_settings()

# Global Qdrant client — thread-safe, reusable
_qdrant_client: QdrantClient | None = None


def init_qdrant() -> QdrantClient:
    """Initialize the Qdrant client. Called during app startup."""
    global _qdrant_client
    _qdrant_client = QdrantClient(
        url=settings.qdrant_url,
        timeout=30,
    )
    return _qdrant_client


def close_qdrant() -> None:
    """Close the Qdrant client. Called during app shutdown."""
    global _qdrant_client
    if _qdrant_client:
        _qdrant_client.close()
        _qdrant_client = None


def get_qdrant() -> QdrantClient:
    """
    FastAPI dependency that provides the Qdrant client.

    Usage:
        @router.get("/search")
        async def search(qdrant: QdrantClient = Depends(get_qdrant)):
            ...
    """
    if _qdrant_client is None:
        raise RuntimeError("Qdrant not initialized. Call init_qdrant() first.")
    return _qdrant_client
