"""
Chat service for managing conversations and integrating with the RAG pipeline.
"""

import json
import uuid
from typing import List, AsyncGenerator
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from langchain_core.messages import HumanMessage, AIMessage

from app.models.conversation import Conversation, Message
from app.services.rag import RagPipeline
from app.core.qdrant import get_qdrant
from app.services.vector_store import VectorStoreService


class ChatService:
    def __init__(self, db: AsyncSession):
        self.db = db
        # Initialize RAG Pipeline
        qdrant = get_qdrant()
        vector_store = VectorStoreService(qdrant)
        self.rag_pipeline = RagPipeline(vector_store)

    async def create_conversation(self, user_id: uuid.UUID, title: str = "New Conversation") -> Conversation:
        """Create a new conversation."""
        conversation = Conversation(user_id=user_id, title=title)
        self.db.add(conversation)
        await self.db.commit()
        await self.db.refresh(conversation)
        return conversation

    async def get_user_conversations(self, user_id: uuid.UUID) -> List[Conversation]:
        """Get all conversations for a user."""
        stmt = (
            select(Conversation)
            .where(Conversation.user_id == user_id)
            .order_by(Conversation.updated_at.desc())
        )
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def get_conversation(self, conversation_id: uuid.UUID, user_id: uuid.UUID) -> Conversation:
        """Get a specific conversation with all messages."""
        stmt = (
            select(Conversation)
            .options(selectinload(Conversation.messages))
            .where(Conversation.id == conversation_id, Conversation.user_id == user_id)
        )
        result = await self.db.execute(stmt)
        conversation = result.scalar_one_or_none()
        
        if not conversation:
            raise HTTPException(status_code=404, detail="Conversation not found")
            
        return conversation

    async def delete_conversation(self, conversation_id: uuid.UUID, user_id: uuid.UUID) -> None:
        """Delete a conversation."""
        conversation = await self.get_conversation(conversation_id, user_id)
        await self.db.delete(conversation)
        await self.db.commit()

    async def add_message_and_get_response_stream(
        self, conversation_id: uuid.UUID, user_id: uuid.UUID, content: str
    ) -> AsyncGenerator[str, None]:
        """
        Add a user message, run the RAG pipeline streaming, and save the AI response.
        We stream server-sent events (SSE) compatible format.
        """
        conversation = await self.get_conversation(conversation_id, user_id)
        
        # 1. Update title if it's the first message
        if len(conversation.messages) == 0:
            conversation.title = content[:50] + ("..." if len(content) > 50 else "")
            
        # 2. Save user message
        user_msg = Message(
            conversation_id=conversation_id,
            role="user",
            content=content
        )
        self.db.add(user_msg)
        await self.db.commit()
        
        # 3. Format chat history for LangChain
        chat_history = []
        for msg in conversation.messages:
            if msg.role == "user":
                chat_history.append(HumanMessage(content=msg.content))
            else:
                chat_history.append(AIMessage(content=msg.content))
                
        # 4. Stream response and build full answer
        full_answer = ""
        citations = []
        
        # Instead of just streaming tokens, we also want citations. 
        # LangGraph astream_events provides a way to get both.
        # But we can also run run() to get everything at once if streaming is too complex,
        # however, streaming is a requirement. 
        # We'll use the graph's astream_events to stream tokens and capture citations.
        
        state_input = {
            "question": content,
            "user_id": str(user_id),
            "chat_history": chat_history,
            "context_docs": [],
            "citations": [],
            "answer": ""
        }
        
        try:
            async for event in self.rag_pipeline.graph.astream_events(state_input, version="v2"):
                kind = event["event"]
                name = event["name"]
                
                if kind == "on_chat_model_stream":
                    chunk = event["data"]["chunk"]
                    if hasattr(chunk, "content") and chunk.content:
                        token = chunk.content
                        full_answer += token
                        # Yield standard SSE data
                        yield f"data: {json.dumps({'type': 'token', 'content': token})}\n\n"
                        
                elif kind == "on_node_end" and name == "retrieve":
                    # Capture citations from state
                    citations = event["data"]["output"].get("citations", [])
                    yield f"data: {json.dumps({'type': 'citations', 'citations': citations})}\n\n"
                    
            # 5. Save AI message to DB
            ai_msg = Message(
                conversation_id=conversation_id,
                role="assistant",
                content=full_answer,
                citations_json=json.dumps(citations) if citations else None
            )
            self.db.add(ai_msg)
            
            # Update conversation timestamp
            conversation.updated_at = ai_msg.created_at
            
            await self.db.commit()
            
            # Send done event
            yield f"data: {json.dumps({'type': 'done'})}\n\n"
            
        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"
