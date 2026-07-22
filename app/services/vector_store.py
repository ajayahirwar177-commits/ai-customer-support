"""
Qdrant vector store service for hybrid search (dense + sparse).
"""

import uuid
import logging
from typing import List, Dict, Any

from qdrant_client import QdrantClient, models

# fastembed is required for generating sparse vectors locally
try:
    from fastembed import SparseTextEmbedding
except ImportError:
    SparseTextEmbedding = None

from app.core.config import get_settings
from app.services.embedding import get_embedding_service

settings = get_settings()
logger = logging.getLogger(__name__)

class VectorStoreService:
    """Service to interact with Qdrant for hybrid search."""
    
    def __init__(self, qdrant: QdrantClient):
        self.qdrant = qdrant
        self.collection_name = settings.qdrant_collection_name
        self.embedding_service = get_embedding_service()
        self.ensure_collection()
        
        # Initialize sparse embedding model
        self.sparse_model = None
        if SparseTextEmbedding is not None and settings.use_local_embeddings:
            try:
                # BM25-based sparse model supported by Qdrant natively
                self.sparse_model = SparseTextEmbedding(model_name="Qdrant/bm25")
            except Exception as exc:
                logger.warning("Sparse embeddings unavailable; using dense search: %s", exc)

    def ensure_collection(self):
        """Ensure the collection exists with dense and sparse vector configurations."""
        if not self.qdrant.collection_exists(self.collection_name):
            self.qdrant.create_collection(
                collection_name=self.collection_name,
                vectors_config={
                    "dense": models.VectorParams(
                        size=settings.embedding_dimension,
                        distance=models.Distance.COSINE
                    ),
                },
                sparse_vectors_config={
                    "sparse": models.SparseVectorParams(
                        index=models.SparseIndexParams(on_disk=True)
                    )
                }
            )

    def upsert_chunks(self, document_id: str, user_id: str, filename: str, chunks: List[str]):
        """Embed and upsert document chunks into Qdrant."""
        if not chunks:
            return

        # 1. Generate Dense Vectors using our Interface (Groq or Mock)
        dense_vectors = self.embedding_service.embed_texts(chunks)
        
        # 2. Generate Sparse Vectors using FastEmbed (BM25)
        sparse_vectors = None
        if self.sparse_model:
            sparse_vectors = list(self.sparse_model.embed(chunks))

        # 3. Build points with metadata
        points = []
        for i, (chunk, dense) in enumerate(zip(chunks, dense_vectors)):
            point_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{document_id}_{i}"))
            
            # Construct the multi-vector payload
            vector_payload = {"dense": dense}
            if sparse_vectors:
                sv = sparse_vectors[i]
                vector_payload["sparse"] = models.SparseVector(
                    indices=sv.indices.tolist(),
                    values=sv.values.tolist()
                )

            points.append(
                models.PointStruct(
                    id=point_id,
                    vector=vector_payload,
                    payload={
                        "document_id": document_id,
                        "user_id": user_id,
                        "filename": filename,
                        "chunk_index": i,
                        "content": chunk,
                    }
                )
            )
            
        self.qdrant.upsert(
            collection_name=self.collection_name,
            points=points
        )

    def delete_document(self, document_id: str):
        """Remove all points associated with a document."""
        self.qdrant.delete(
            collection_name=self.collection_name,
            points_selector=models.Filter(
                must=[
                    models.FieldCondition(
                        key="document_id",
                        match=models.MatchValue(value=document_id)
                    )
                ]
            )
        )

    def search_hybrid(self, query: str, user_id: str, limit: int = settings.retrieval_top_k) -> List[Dict[str, Any]]:
        """
        Perform hybrid search using dense and sparse vectors, 
        fused with Reciprocal Rank Fusion (RRF).
        Filters by user_id.
        """
        # Generate query vectors
        dense_query = self.embedding_service.embed_texts([query])[0]
        
        prefetch_queries = [
            models.Prefetch(
                query=dense_query,
                using="dense",
                limit=limit * 2,
            )
        ]
        
        if self.sparse_model:
            sparse_q = list(self.sparse_model.embed([query]))[0]
            prefetch_queries.append(
                models.Prefetch(
                    query=models.SparseVector(
                        indices=sparse_q.indices.tolist(),
                        values=sparse_q.values.tolist()
                    ),
                    using="sparse",
                    limit=limit * 2,
                )
            )

        results = self.qdrant.query_points(
            collection_name=self.collection_name,
            prefetch=prefetch_queries,
            query=models.FusionQuery(fusion=models.Fusion.RRF),
            query_filter=models.Filter(
                must=[
                    models.FieldCondition(
                        key="user_id",
                        match=models.MatchValue(value=user_id)
                    )
                ]
            ),
            limit=limit,
            with_payload=True
        )
        
        return [
            {
                "score": res.score,
                "content": res.payload["content"],
                "document_id": res.payload["document_id"],
                "filename": res.payload["filename"],
                "chunk_index": res.payload["chunk_index"],
            }
            for res in results.points if res.payload
        ]
