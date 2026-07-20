"""
Chat Pydantic schemas.
"""

from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional
import uuid
from datetime import datetime

class CitationSchema(BaseModel):
    text: str
    document_id: str
    filename: str
    chunk_index: int
    relevance_score: float = 0.0

class MessageSchema(BaseModel):
    id: uuid.UUID
    role: str
    content: str
    citations: Optional[List[CitationSchema]] = None
    created_at: datetime

    class Config:
        from_attributes = True

class ConversationSchema(BaseModel):
    id: uuid.UUID
    title: str
    created_at: datetime
    updated_at: datetime
    messages: List[MessageSchema] = []

    class Config:
        from_attributes = True

class ConversationListSchema(BaseModel):
    id: uuid.UUID
    title: str
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

class ChatRequestSchema(BaseModel):
    message: str = Field(..., min_length=1)
    
class ChatResponseSchema(BaseModel):
    message: MessageSchema
