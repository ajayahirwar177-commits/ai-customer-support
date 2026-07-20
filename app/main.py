"""
FastAPI application factory with lifespan management.

The lifespan context manager handles startup/shutdown of all
infrastructure connections (DB, Redis, Qdrant). This ensures
clean resource management and makes testing easier.
"""

import logging
from contextlib import asynccontextmanager

import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from app.core.config import get_settings
from app.core.redis import init_redis, close_redis
from app.core.qdrant import init_qdrant, close_qdrant
from app.routers import health, auth, documents, chat

logger = logging.getLogger(__name__)
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Manage application lifecycle — startup and shutdown hooks.

    Startup: Initialize connections to PostgreSQL, Redis, Qdrant.
    Shutdown: Close all connections gracefully.
    """
    # ── Startup ─────────────────────────────────────────────────────
    logger.info("Starting Enterprise AI Knowledge Assistant...")

    # Redis
    try:
        await init_redis()
        logger.info("✓ Redis connected")
    except Exception as e:
        logger.warning(f"✗ Redis connection failed: {e} (non-fatal, will retry)")

    # Qdrant
    try:
        init_qdrant()
        logger.info("✓ Qdrant connected")
    except Exception as e:
        logger.warning(f"✗ Qdrant connection failed: {e} (non-fatal, will retry)")

    logger.info(f"✓ Application ready — GROQ key: {'configured' if settings.has_groq_key else 'NOT SET (using mock LLM)'}")

    yield

    # ── Shutdown ────────────────────────────────────────────────────
    logger.info("Shutting down...")
    await close_redis()
    close_qdrant()
    logger.info("✓ All connections closed")


def create_app() -> FastAPI:
    """
    Application factory — creates and configures the FastAPI app.

    Using a factory pattern allows us to create different app instances
    for testing (with overridden dependencies) vs. production.
    """
    app = FastAPI(
        title=settings.app_title,
        description="Production-grade RAG chatbot with hybrid search, streaming, and citations",
        version="1.0.0",
        lifespan=lifespan,
    )

    # ── CORS Middleware ─────────────────────────────────────────────
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ── Routers ─────────────────────────────────────────────────────
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(documents.router)
    app.include_router(chat.router)

    # ── Static Files (Frontend) ─────────────────────────────────────
    frontend_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "frontend")
    if os.path.exists(frontend_dir):
        app.mount("/static", StaticFiles(directory=frontend_dir), name="static")
        
        @app.get("/")
        async def serve_frontend():
            return FileResponse(os.path.join(frontend_dir, "index.html"))

    return app


# Create the app instance — used by uvicorn
app = create_app()
