"""
Chat Router.
"""

import uuid
from typing import List
from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.middleware.auth import get_current_user
from app.models.user import User
from app.schemas.chat import ConversationSchema, ConversationListSchema, ChatRequestSchema
from app.services.chat import ChatService

router = APIRouter(prefix="/chat", tags=["chat"])


def get_chat_service(db: AsyncSession = Depends(get_db)) -> ChatService:
    return ChatService(db)


@router.post("/conversations", response_model=ConversationListSchema)
async def create_conversation(
    current_user: User = Depends(get_current_user),
    chat_service: ChatService = Depends(get_chat_service)
):
    """Create a new conversation thread."""
    return await chat_service.create_conversation(current_user.id)


@router.get("/conversations", response_model=List[ConversationListSchema])
async def list_conversations(
    current_user: User = Depends(get_current_user),
    chat_service: ChatService = Depends(get_chat_service)
):
    """List all conversations for the current user."""
    return await chat_service.get_user_conversations(current_user.id)


@router.get("/conversations/{conversation_id}", response_model=ConversationSchema)
async def get_conversation(
    conversation_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    chat_service: ChatService = Depends(get_chat_service)
):
    """Get a specific conversation and its messages."""
    return await chat_service.get_conversation(conversation_id, current_user.id)


@router.delete("/conversations/{conversation_id}", status_code=204)
async def delete_conversation(
    conversation_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    chat_service: ChatService = Depends(get_chat_service)
):
    """Delete a conversation."""
    await chat_service.delete_conversation(conversation_id, current_user.id)


@router.post("/conversations/{conversation_id}/messages")
async def send_message(
    conversation_id: uuid.UUID,
    request: ChatRequestSchema,
    current_user: User = Depends(get_current_user),
    chat_service: ChatService = Depends(get_chat_service)
):
    """
    Send a message to a conversation and get a streaming response.
    Returns Server-Sent Events (SSE).
    """
    # Verify conversation exists and belongs to user
    await chat_service.get_conversation(conversation_id, current_user.id)
    
    return StreamingResponse(
        chat_service.add_message_and_get_response_stream(
            conversation_id, current_user.id, request.message
        ),
        media_type="text/event-stream"
    )
