"""
Document repository — data access for documents and chunks.
"""

import uuid
from typing import List, Optional, Tuple

from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.document import Document, DocumentChunk, DocumentStatus


class DocumentRepository:
    """Data access methods for Document and DocumentChunk models."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_document(
        self, user_id: uuid.UUID, filename: str, file_type: str, file_size: int
    ) -> Document:
        """Create a new document record with PROCESSING status."""
        doc = Document(
            user_id=user_id,
            filename=filename,
            file_type=file_type,
            file_size=file_size,
            status=DocumentStatus.PROCESSING.value,
        )
        self.db.add(doc)
        await self.db.flush()
        await self.db.refresh(doc)
        return doc

    async def get_by_id(self, document_id: uuid.UUID, user_id: Optional[uuid.UUID] = None) -> Optional[Document]:
        """Get a document by ID. If user_id is provided, ensures ownership."""
        stmt = select(Document).where(Document.id == document_id)
        if user_id:
            stmt = stmt.where(Document.user_id == user_id)
            
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_user_documents(
        self, user_id: uuid.UUID, skip: int = 0, limit: int = 100
    ) -> Tuple[List[Document], int]:
        """Get paginated list of documents for a user, plus total count."""
        # Get list
        stmt = select(Document).where(Document.user_id == user_id).order_by(Document.created_at.desc()).offset(skip).limit(limit)
        result = await self.db.execute(stmt)
        documents = list(result.scalars().all())
        
        # Get count
        from sqlalchemy import func
        count_stmt = select(func.count()).select_from(Document).where(Document.user_id == user_id)
        count_result = await self.db.execute(count_stmt)
        total = count_result.scalar_one()
        
        return documents, total

    async def update_status(
        self, document_id: uuid.UUID, status: DocumentStatus, chunk_count: int = 0, error_message: str = None
    ) -> Optional[Document]:
        """Update the status and chunk count of a document."""
        doc = await self.get_by_id(document_id)
        if doc:
            doc.status = status.value
            doc.chunk_count = chunk_count
            if error_message:
                doc.error_message = error_message
            await self.db.flush()
        return doc

    async def create_chunks(self, document_id: uuid.UUID, chunks: List[str]) -> None:
        """Bulk insert document chunks into the database."""
        # A more efficient approach for large lists is bulk_insert_mappings, but for ORM simplicity:
        doc_chunks = []
        for i, text in enumerate(chunks):
            # approximate token count, tiktoken is more accurate but we stored it loosely here
            # in a real app we might pass the exact token count down
            token_count = len(text.split()) * 1.3
            doc_chunks.append(
                DocumentChunk(
                    document_id=document_id,
                    chunk_index=i,
                    content=text,
                    token_count=int(token_count)
                )
            )
        self.db.add_all(doc_chunks)
        await self.db.flush()

    async def delete_document(self, document_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        """Delete a document and its chunks (cascade). Returns True if deleted."""
        stmt = delete(Document).where(Document.id == document_id, Document.user_id == user_id)
        result = await self.db.execute(stmt)
        await self.db.flush()
        return result.rowcount > 0
