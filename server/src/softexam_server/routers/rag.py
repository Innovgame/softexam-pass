"""Compliant preset-only textbook RAG explain router (NO free-text chatbox)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from softexam_server.config import ServerSettings
from softexam_server.deps import get_app_settings, get_db
from softexam_server.models import Question
from softexam_server.rag.explainer import explain_question
from softexam_server.schemas import RagExplainRequest, RagExplainResponse

router = APIRouter(prefix="/api/v1/rag", tags=["rag"])


@router.post("/explain", response_model=RagExplainResponse)
def rag_explain(
    req: RagExplainRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: ServerSettings = Depends(get_app_settings),
) -> RagExplainResponse:
    question = db.get(Question, req.question_uid)
    if question is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Question not found: {req.question_uid}",
        )

    embedder = request.app.state.embedder
    return explain_question(
        db,
        question=question,
        followup=req.followup,
        settings=settings,
        embedder=embedder,
        force_refresh=req.force_refresh,
    )
