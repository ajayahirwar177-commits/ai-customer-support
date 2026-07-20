"""
Document text extraction and chunking utilities.
"""

import io
from typing import List

import tiktoken
from pypdf import PdfReader
from docx import Document as DocxDocument
from pptx import Presentation

from app.core.config import get_settings

settings = get_settings()

class TextExtractor:
    """Extracts text from various document formats."""

    @staticmethod
    def extract_from_pdf(file_content: bytes) -> str:
        """Extract text from PDF."""
        pdf = PdfReader(io.BytesIO(file_content))
        text = []
        for page in pdf.pages:
            page_text = page.extract_text()
            if page_text:
                text.append(page_text)
        return "\n\n".join(text)

    @staticmethod
    def extract_from_docx(file_content: bytes) -> str:
        """Extract text from Word document."""
        doc = DocxDocument(io.BytesIO(file_content))
        text = [paragraph.text for paragraph in doc.paragraphs if paragraph.text]
        return "\n\n".join(text)

    @staticmethod
    def extract_from_pptx(file_content: bytes) -> str:
        """Extract text from PowerPoint."""
        prs = Presentation(io.BytesIO(file_content))
        text = []
        for slide in prs.slides:
            for shape in slide.shapes:
                if hasattr(shape, "text") and shape.text:
                    text.append(shape.text)
        return "\n\n".join(text)

    @classmethod
    def extract(cls, file_content: bytes, filename: str) -> str:
        """Route to appropriate extractor based on file extension."""
        ext = filename.lower().split('.')[-1]
        if ext == 'pdf':
            return cls.extract_from_pdf(file_content)
        elif ext in ['doc', 'docx']:
            return cls.extract_from_docx(file_content)
        elif ext in ['ppt', 'pptx']:
            return cls.extract_from_pptx(file_content)
        else:
            raise ValueError(f"Unsupported file type: {ext}")


class TokenChunker:
    """Chunks text based on token limits."""

    def __init__(self, chunk_size: int = settings.chunk_size, chunk_overlap: int = settings.chunk_overlap):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        # Use cl100k_base which is used by modern models
        self.encoder = tiktoken.get_encoding("cl100k_base")

    def chunk_text(self, text: str) -> List[str]:
        """Split text into overlapping chunks of tokens."""
        tokens = self.encoder.encode(text)
        chunks = []
        
        if not tokens:
            return []

        start = 0
        while start < len(tokens):
            end = min(start + self.chunk_size, len(tokens))
            chunk_tokens = tokens[start:end]
            chunks.append(self.encoder.decode(chunk_tokens))
            
            if end == len(tokens):
                break
                
            start += self.chunk_size - self.chunk_overlap

        return chunks
