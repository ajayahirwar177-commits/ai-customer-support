"""
Tests for document ingestion endpoints.
"""

import uuid
import pytest
from httpx import AsyncClient

class TestDocuments:
    """Tests for document endpoints."""

    @pytest.mark.asyncio
    async def test_upload_invalid_type(self, client: AsyncClient, auth_headers):
        """Uploading non-supported files should return 400."""
        # Create a dummy txt file
        files = {"file": ("test.txt", b"some text content", "text/plain")}
        response = await client.post(
            "/documents/upload",
            headers=auth_headers,
            files=files
        )
        assert response.status_code == 400
        assert "Unsupported file type" in response.json()["detail"]

    @pytest.mark.asyncio
    async def test_list_documents_empty(self, client: AsyncClient, auth_headers):
        """Listing documents for a new user should be empty."""
        response = await client.get("/documents/", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 0
        assert len(data["documents"]) == 0

    @pytest.mark.asyncio
    async def test_hybrid_search_service(self, db_session, test_user):
        """Test that the vector store can insert and retrieve via hybrid search."""
        from app.core.qdrant import get_qdrant
        from app.services.vector_store import VectorStoreService
        
        # 1. Setup service
        qdrant = get_qdrant()
        vector_store = VectorStoreService(qdrant)
        
        # 2. Insert dummy chunks
        doc_id = str(uuid.uuid4())
        chunks = [
            "The fast brown fox jumps over the lazy dog.",
            "PostgreSQL is an open-source relational database.",
            "Qdrant supports dense and sparse vectors natively."
        ]
        vector_store.upsert_chunks(
            document_id=doc_id,
            user_id=str(test_user.id),
            filename="test.txt",
            chunks=chunks
        )
        
        # 3. Query
        results = vector_store.search_hybrid(
            query="relational database",
            user_id=str(test_user.id),
            limit=2
        )
        
        # 4. Verify
        assert len(results) > 0
        # The best match should be the postgresql chunk
        assert "PostgreSQL" in results[0]["content"]
        
        # Clean up
        vector_store.delete_document(doc_id)
