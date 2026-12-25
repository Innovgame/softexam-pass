"""FastAPI application factory with dual-dialect DB, GZip compression, and /api/v1 routers."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from softexam_server import __version__
from softexam_server.config import ServerSettings, get_settings
from softexam_server.db import DatabaseManager, init_database
from softexam_server.rag.embeddings import EmbeddingProvider, build_embedding_provider
from softexam_server.routers import (
    admin,
    auth,
    feedback,
    health,
    notifications,
    notify,
    progress,
    rag,
    search,
    sync,
)


def create_app(
    *,
    settings: ServerSettings | None = None,
    embedder: EmbeddingProvider | None = None,
    auto_init_db: bool = True,
) -> FastAPI:
    """Create a configured FastAPI app instance (supports isolated test overrides)."""
    resolved_settings = settings or get_settings()
    db_manager = DatabaseManager(resolved_settings)
    resolved_embedder = embedder or build_embedding_provider(resolved_settings)

    if auto_init_db:
        init_database(db_manager.engine)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        yield
        db_manager.dispose()

    app = FastAPI(
        title="softexam-pass API",
        version=__version__,
        description="软考通关（软件设计师 · 上午综合知识）FastAPI + pgvector 教材 RAG 与热更新服务端",
        lifespan=lifespan,
    )

    app.state.settings = resolved_settings
    app.state.db_manager = db_manager
    app.state.embedder = resolved_embedder

    app.add_middleware(GZipMiddleware, minimum_size=400)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(sync.router)
    app.include_router(progress.router)
    app.include_router(rag.router)
    app.include_router(search.router)
    app.include_router(feedback.router)
    app.include_router(notify.router)
    app.include_router(notifications.router)
    app.include_router(admin.router)
    app.include_router(admin.ui_router)

    return app


app = create_app()
