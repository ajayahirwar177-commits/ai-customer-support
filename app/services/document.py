"""
Document service — orchestrates file ingestion, extraction, chunking, and embedding.
"""

import logging
import uuid
from typing import List, Tuple

from sqlalchemy.ext.asyncio import AsyncSession
from qdrant_client import QdrantClient

from app.core.config import get_settings
from app.models.document import Document, DocumentStatus
from app.repositories.document import DocumentRepository
from app.services.ingestion import TextExtractor, TokenChunker
from app.services.vector_store import VectorStoreService

logger = logging.getLogger(__name__)
settings = get_settings()

class DocumentService:
    """Business logic for document management and RAG ingestion."""

    def __init__(self, db: AsyncSession, qdrant: QdrantClient):
        self.repo = DocumentRepository(db)
        self.vector_store = VectorStoreService(qdrant)
        # In a real app with multiple workers, db session might not be safe to pass 
        # to background tasks directly without recreating it, but for simplicity we'll 
        # structure this so the background task uses its own session.

    async def initiate_upload(
        self, user_id: uuid.UUID, filename: str, file_type: str, file_size: int
    ) -> Document:
        """Create the document record and return it. Processing happens later."""
        # Validate size
        if file_size > settings.max_upload_size_bytes:
            raise ValueError(f"File exceeds maximum size of {settings.max_upload_size_mb}MB")
            
        return await self.repo.create_document(
            user_id=user_id, 
            filename=filename, 
            file_type=file_type, 
            file_size=file_size
        )

    async def get_document(self, document_id: uuid.UUID, user_id: uuid.UUID) -> Document:
        """Get a document by ID."""
        doc = await self.repo.get_by_id(document_id, user_id)
        if not doc:
            raise ValueError("Document not found")
        return doc

    async def list_documents(self, user_id: uuid.UUID, skip: int = 0, limit: int = 100) -> Tuple[List[Document], int]:
        """List user's documents."""
        return await self.repo.get_user_documents(user_id, skip, limit)

    async def delete_document(self, document_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        """Delete from Postgres and Qdrant."""
        # 1. Delete from Vector DB
        try:
            self.vector_store.delete_document(str(document_id))
        except Exception as e:
            logger.error(f"Failed to delete document vectors from Qdrant: {e}")
            # Continue to delete from postgres anyway to avoid zombie records
            
        # 2. Delete from Postgres
        return await self.repo.delete_document(document_id, user_id)


# Function to be used as a FastAPI Background Task
async def process_document_background(
    document_id: uuid.UUID, 
    user_id: uuid.UUID,
    filename: str,
    file_content: bytes, 
    db: AsyncSession,
    qdrant: QdrantClient
):
    """
    Background task to extract text, chunk it, embed it, and save to Qdrant/Postgres.
    """
    repo = DocumentRepository(db)
    vector_store = VectorStoreService(qdrant)
    
    try:
        logger.info(f"Starting processing for document {document_id}")
        
        # 1. Extract text
        text = TextExtractor.extract(file_content, filename)
        
        # 2. Chunk text
        chunker = TokenChunker()
        chunks = chunker.chunk_text(text)
        
        if not chunks:
            await repo.update_status(
                document_id, DocumentStatus.ERROR, error_message="No text could be extracted."
            )
            await db.commit()
            return

        # 3. Save chunks to Postgres
        await repo.create_chunks(document_id, chunks)
        
        # 4. Embed and upsert to Qdrant
        vector_store.upsert_chunks(
            document_id=str(document_id),
            user_id=str(user_id),
            filename=filename,
            chunks=chunks
        )
        
        # 5. Mark ready
        await repo.update_status(document_id, DocumentStatus.READY, chunk_count=len(chunks))
        await db.commit()
        logger.info(f"Successfully processed document {document_id} with {len(chunks)} chunks.")
        
    except Exception as e:
        logger.error(f"Error processing document {document_id}: {e}", exc_info=True)
        await db.rollback() # rollback chunk inserts if failure
        # start a new transaction to save the error state
        try:
            await repo.update_status(
                document_id, DocumentStatus.ERROR, error_message=str(e)
            )
            await db.commit()
        except Exception as inner_e:
            logger.error(f"Failed to update error status: {inner_e}")
