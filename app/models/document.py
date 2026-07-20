"""
Document and DocumentChunk SQLAlchemy ORM models.

Documents represent uploaded files (PDF, DOCX, PPTX).
DocumentChunks represent the text fragments extracted from documents,
which are stored both in Postgres (for persistence) and Qdrant (as vectors).
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import String, Integer, DateTime, Text, ForeignKey, Enum as SAEnum
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

import enum


class DocumentStatus(str, enum.Enum):
    """Processing status of a document."""
    PROCESSING = "processing"
    READY = "ready"
    ERROR = "error"


class Document(Base):
    """
    Represents an uploaded document.

    Tracks the file metadata and processing status.
    Chunks are created asynchronously during ingestion.
    """

    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    filename: Mapped[str] = mapped_column(String(500), nullable=False)
    file_type: Mapped[str] = mapped_column(String(20), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    chunk_count: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(
        String(20),
        default=DocumentStatus.PROCESSING.value,
        nullable=False,
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # Relationship to chunks
    chunks: Mapped[list["DocumentChunk"]] = relationship(
        back_populates="document",
        cascade="all, delete-orphan",
    )


class DocumentChunk(Base):
    """
    A text fragment extracted from a document.

    Each chunk is:
    1. Stored in Postgres (for persistence and full-text fallback)
    2. Embedded as a vector in Qdrant (for similarity search)

    The chunk_index preserves ordering within the original document,
    which is important for reconstructing context.
    """

    __tablename__ = "document_chunks"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    token_count: Mapped[int] = mapped_column(Integer, nullable=False)
    # Store any extra metadata as JSON string (page numbers, section headers, etc.)
    metadata_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Relationship back to parent document
    document: Mapped["Document"] = relationship(back_populates="chunks")
