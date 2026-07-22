"""
Documents router — handle file uploads, listing, and deletion.
"""

import uuid

from fastapi import APIRouter, Depends, UploadFile, File, BackgroundTasks, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from qdrant_client import QdrantClient

from app.core.dependencies import get_db, get_qdrant
from app.middleware.auth import get_current_user
from app.models.user import User
from app.schemas.document import DocumentUploadResponse, DocumentDetailResponse, DocumentListResponse
from app.services.document import DocumentService, process_document_background

router = APIRouter(prefix="/documents", tags=["documents"])

@router.post("/upload", response_model=DocumentUploadResponse, status_code=202)
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    qdrant: QdrantClient = Depends(get_qdrant),
):
    """
    Upload a document (PDF, DOCX, PPTX) for ingestion.
    Processing happens in the background.
    """
    ext = file.filename.lower().split('.')[-1]
    if ext not in ['pdf', 'doc', 'docx', 'ppt', 'pptx']:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file type. Please upload PDF, DOCX, or PPTX."
        )

    content = await file.read()
    file_size = len(content)
    
    service = DocumentService(db, qdrant)
    try:
        doc = await service.initiate_upload(
            user_id=current_user.id,
            filename=file.filename,
            file_type=ext,
            file_size=file_size
        )
        # The background task uses a separate session, so make the parent row
        # visible before it inserts document chunks.
        await db.commit()
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
        
    # Queue the background task
    # Note: sharing the db session with background task can cause issues if the HTTP response 
    # closes the session. A robust implementation creates a new session in the background task.
    # We will let fastapi handle the commit of the current session, and the background task 
    # will run after the response is sent. However, fastapi's standard Depends(get_db) closes 
    # the session. So we must use an independent session mechanism or pass the data.
    # For this implementation, we will trust FastAPI's handling if BackgroundTasks is used in same request context,
    # but to be completely safe, one should use `async_session_factory()` inside `process_document_background`.
    
    # Let's import our factory to create a dedicated session for the background task
    from app.core.database import async_session_factory
    
    async def bg_wrapper():
        async with async_session_factory() as bg_db:
            await process_document_background(
                document_id=doc.id,
                user_id=current_user.id,
                filename=file.filename,
                file_content=content,
                db=bg_db,
                qdrant=qdrant
            )
            
    background_tasks.add_task(bg_wrapper)
    
    return DocumentUploadResponse.model_validate(doc)


@router.get("/", response_model=DocumentListResponse)
async def list_documents(
    skip: int = 0,
    limit: int = 100,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    qdrant: QdrantClient = Depends(get_qdrant),
):
    """List all documents for the current user."""
    service = DocumentService(db, qdrant)
    docs, total = await service.list_documents(current_user.id, skip, limit)
    
    return DocumentListResponse(
        documents=[DocumentDetailResponse.model_validate(d) for d in docs],
        total=total
    )


@router.get("/{document_id}", response_model=DocumentDetailResponse)
async def get_document(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    qdrant: QdrantClient = Depends(get_qdrant),
):
    """Get details and processing status of a specific document."""
    service = DocumentService(db, qdrant)
    try:
        doc = await service.get_document(document_id, current_user.id)
        return DocumentDetailResponse.model_validate(doc)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")


@router.delete("/{document_id}", status_code=204)
async def delete_document(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    qdrant: QdrantClient = Depends(get_qdrant),
):
    """Delete a document and all its chunks."""
    service = DocumentService(db, qdrant)
    deleted = await service.delete_document(document_id, current_user.id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
