"""Health check router."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from softexam_server.deps import get_db
from softexam_server.models import Chapter, KnowledgeChunk, Question
from softexam_server.schemas import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health_check(db: Session = Depends(get_db)) -> HealthResponse:
    dialect = db.bind.dialect.name if db.bind is not None else "unknown"
    chapters_count = int(db.scalar(select(func.count()).select_from(Chapter)) or 0)
    questions_count = int(db.scalar(select(func.count()).select_from(Question)) or 0)
    chunks_count = int(db.scalar(select(func.count()).select_from(KnowledgeChunk)) or 0)
    return HealthResponse(
        status="ok",
        database=dialect,
        chapters_count=chapters_count,
        questions_count=questions_count,
        knowledge_chunks_count=chunks_count,
    )
