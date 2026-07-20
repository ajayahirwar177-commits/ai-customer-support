"""
RAG Pipeline using LangGraph and LangChain.

This service defines a state graph for answering questions based on 
retrieved context from the vector store.
"""

import os
from typing import List, Dict, Any, AsyncGenerator
from typing_extensions import TypedDict

from langchain_core.messages import BaseMessage, HumanMessage, AIMessage, SystemMessage
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langgraph.graph import StateGraph, START, END

from app.core.config import get_settings
from app.services.vector_store import VectorStoreService

settings = get_settings()

class RagState(TypedDict):
    """The state of the RAG pipeline."""
    question: str
    user_id: str
    chat_history: List[BaseMessage]
    context_docs: List[Dict[str, Any]]
    answer: str
    citations: List[Dict[str, Any]]


class RagPipeline:
    def __init__(self, vector_store: VectorStoreService):
        self.vector_store = vector_store
        
        # Determine whether to use mock or real LLM based on environment
        # Real implementation uses ChatOpenAI
        if settings.groq_api_key == "mock":
            # For testing without an API key, we could use a mock class, but LangChain
            # doesn't have a simple async FakeListChatModel that streams easily.
            # We will use ChatOpenAI and handle errors, or provide a custom fallback.
            self.llm = ChatOpenAI(
                model=settings.groq_model,
                api_key="mock",
                base_url="https://api.groq.com/openai/v1",
                temperature=0.0,
                streaming=True
            )
        else:
            self.llm = ChatOpenAI(
                model=settings.groq_model,
                api_key=settings.groq_api_key,
                base_url="https://api.groq.com/openai/v1",
                temperature=0.0,
                streaming=True
            )
            
        self.graph = self._build_graph()
        
    def _build_graph(self):
        """Construct the LangGraph workflow."""
        workflow = StateGraph(RagState)
        
        workflow.add_node("retrieve", self.retrieve_node)
        workflow.add_node("generate", self.generate_node)
        
        workflow.add_edge(START, "retrieve")
        workflow.add_edge("retrieve", "generate")
        workflow.add_edge("generate", END)
        
        return workflow.compile()
        
    async def retrieve_node(self, state: RagState) -> Dict[str, Any]:
        """Node that retrieves context from the vector store."""
        question = state["question"]
        user_id = state["user_id"]
        
        # Hybrid search
        results = self.vector_store.search_hybrid(
            query=question,
            user_id=user_id,
            limit=settings.retrieval_top_k
        )
        
        # Format citations
        citations = []
        for i, res in enumerate(results):
            citations.append({
                "text": res["content"],
                "document_id": res["document_id"],
                "filename": res["filename"],
                "chunk_index": res["chunk_index"],
                "relevance_score": res.get("score", 0.0)
            })
            
        return {"context_docs": results, "citations": citations}

    async def generate_node(self, state: RagState) -> Dict[str, Any]:
        """Node that generates the final answer based on context."""
        question = state["question"]
        context_docs = state["context_docs"]
        chat_history = state.get("chat_history", [])
        
        if not context_docs:
            return {"answer": "I don't have any relevant documents to answer this question. Please upload some documents first."}
            
        # Format context for prompt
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
            HumanMessage(content=question)
        ]
        
        # If API key is mock, return a mock response
        if settings.groq_api_key == "mock":
            return {"answer": "This is a mock answer based on the context."}
            
        response = await self.llm.ainvoke(messages)
        
        return {"answer": str(response.content)}

    async def stream_answer(self, question: str, user_id: str, chat_history: List[BaseMessage]) -> AsyncGenerator[str, None]:
        """
        Stream the answer back. Since we want citations immediately available, 
        we run the retrieval first, then yield the citations, then stream the LLM tokens.
        
        LangGraph's astream() is complex for token-by-token streaming of a single node.
        Instead, we can use astream_events() or just manually do retrieval then stream LLM.
        Given the constraints, running retrieval and then streaming LLM directly is simpler
        for SSE streaming, but we want to use LangGraph.
        """
        
        # To stream tokens from an LLM inside LangGraph, we can use astream_events in langchain>=0.2
        # For simplicity, we will yield events from the graph.
        
        state_input = {
            "question": question,
            "user_id": user_id,
            "chat_history": chat_history,
            "context_docs": [],
            "citations": [],
            "answer": ""
        }
        
        # Using astream_events to get tokens from the ChatOpenAI model
        async for event in self.graph.astream_events(state_input, version="v2"):
            kind = event["event"]
            name = event["name"]
            
            if kind == "on_chat_model_stream":
                # Yield tokens as they arrive
                chunk = event["data"]["chunk"]
                if hasattr(chunk, "content") and chunk.content:
                    yield chunk.content
                    
            elif kind == "on_node_end" and name == "retrieve":
                # After retrieve node, yield a special JSON payload for citations
                # In SSE, we can encode this or just return it as a special token
                # This depends on how the router formats the SSE stream.
                # We will handle citations in the router by fetching the final state,
                # or we can yield it as a special prefix.
                pass
                
        # Return final state
        # Actually, yielding tokens is all we need for the text stream. 
        # The router might need the final citations. We can't return from async gen easily.
        # So we might want the router to run the graph and yield tokens, then save to DB.

    async def run(self, question: str, user_id: str, chat_history: List[BaseMessage]) -> RagState:
        """Run the full graph and return the final state synchronously (awaiting)."""
        state_input = {
            "question": question,
            "user_id": user_id,
            "chat_history": chat_history,
            "context_docs": [],
            "citations": [],
            "answer": ""
        }
        
        final_state = await self.graph.ainvoke(state_input)
        return final_state
