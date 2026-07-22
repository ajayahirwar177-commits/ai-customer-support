"""
Chat service for managing conversations and integrating with the RAG pipeline.
"""

import json
import uuid
from typing import List, AsyncGenerator
from datetime import datetime, timezone
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from langchain_core.messages import HumanMessage, AIMessage, SystemMessage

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

        # Instead of astream_events which can be buggy with some LLM providers,
        # we manually run retrieval, yield citations, and then stream the LLM directly.

        state_input = {
            "question": content,
            "user_id": str(user_id),
            "chat_history": chat_history,
            "context_docs": [],
            "citations": [],
            "answer": ""
        }

        try:
            # 1. Run retrieve node
            retrieval_output = await self.rag_pipeline.retrieve_node(state_input)
            citations = retrieval_output.get("citations", [])
            context_docs = retrieval_output.get("context_docs", [])

            # Yield citations immediately
            yield f"data: {json.dumps({'type': 'citations', 'citations': citations})}\n\n"

            # 2. Prepare context text
            context_text = ""
            for i, doc in enumerate(context_docs):
                context_text += f"\n--- Document {i+1} ({doc['filename']}) ---\n{doc['content']}\n"

            system_prompt = """You are a helpful Enterprise AI Knowledge Assistant.
Answer the user's question using ONLY the provided context documents.
If the answer is not in the context, say "I don't know based on the provided documents."
When you use information from the documents, you can implicitly refer to them, but you don't need to manually write [1] citations unless instructed.
The system will automatically attach the reference sources based on the retrieved context.

Context:
{context}
"""

            messages = [
                SystemMessage(content=system_prompt.format(context=context_text)),
                *chat_history,
                HumanMessage(content=content)
            ]
            
            # 3. Stream from LLM directly
            if self.rag_pipeline.llm:
                async for chunk in self.rag_pipeline.llm.astream(messages):
                    if hasattr(chunk, "content") and chunk.content:
                        token = chunk.content
                        full_answer += token
                        yield f"data: {json.dumps({'type': 'token', 'content': token})}\n\n"
            else:
                # Fallback for mock
                token = "This is a mock answer."
                full_answer += token
                yield f"data: {json.dumps({'type': 'token', 'content': token})}\n\n"
                    
            # 5. Save AI message to DB
            ai_msg = Message(
                conversation_id=conversation_id,
                role="assistant",
                content=full_answer,
                citations_json=json.dumps(citations) if citations else None
            )
            self.db.add(ai_msg)
            
            # Update conversation timestamp
            conversation.updated_at = datetime.now(timezone.utc)
            
            await self.db.commit()
            
            # Send done event
            yield f"data: {json.dumps({'type': 'done'})}\n\n"
            
        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"
