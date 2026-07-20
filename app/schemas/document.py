"""
Pydantic schemas for document ingestion endpoints.
"""

import uuid
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field

from app.models.document import DocumentStatus


class DocumentUploadResponse(BaseModel):
    """Response after initiating a document upload."""
    id: uuid.UUID
    filename: str
    status: DocumentStatus
    message: str = "Document uploaded and processing started in background."

    model_config = {"from_attributes": True}


class DocumentDetailResponse(BaseModel):
    """Detailed information about a document including chunk count."""
    id: uuid.UUID
    filename: str
    file_type: str
    file_size: int
    chunk_count: int
    status: DocumentStatus
    error_message: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class DocumentListResponse(BaseModel):
    """List of documents for a user."""
    documents: List[DocumentDetailResponse]
    total: int
