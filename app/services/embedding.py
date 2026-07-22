"""
Embedding interfaces for dense vector generation.
"""

from abc import ABC, abstractmethod
import logging
from typing import List

from fastembed import TextEmbedding

from app.core.config import get_settings

settings = get_settings()
logger = logging.getLogger(__name__)

class EmbeddingInterface(ABC):
    """Abstract interface for embeddings generation."""
    
    @abstractmethod
    def embed_texts(self, texts: List[str]) -> List[List[float]]:
        pass


class FastEmbedDenseEmbedding(EmbeddingInterface):
    """Real implementation using FastEmbed (local)."""
    
    def __init__(self):
        self.model = TextEmbedding(model_name=settings.groq_embedding_model)
        
    def embed_texts(self, texts: List[str]) -> List[List[float]]:
        # FastEmbed returns a generator of numpy arrays, convert to List[List[float]]
        embeddings = list(self.model.embed(texts))
        return [list(emb) for emb in embeddings]


class MockEmbedding(EmbeddingInterface):
    """Mock implementation returning deterministic vectors for testing."""
    
    def embed_texts(self, texts: List[str]) -> List[List[float]]:
        # Return a simple deterministic vector based on text length, 
        # padded to the required embedding dimension.
        dim = settings.embedding_dimension
        vectors = []
        for text in texts:
            # Just some variation based on content length
            val = float(len(text) % 100) / 100.0
            vectors.append([val] * dim)
        return vectors


def get_embedding_service() -> EmbeddingInterface:
    """Factory that keeps local development usable if model download fails."""
    if not settings.use_local_embeddings:
        return MockEmbedding()

    try:
        return FastEmbedDenseEmbedding()
    except Exception as exc:
        logger.warning("Falling back to deterministic embeddings: %s", exc)
        return MockEmbedding()
