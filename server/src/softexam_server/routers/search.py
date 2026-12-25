"""Unified site search ('一搜三得': textbook chunks + topics + related questions)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from softexam_server.deps import get_db
from softexam_server.rag.retriever import (
    hybrid_retrieve_chunks,
    search_questions,
    search_topics,
)
from softexam_server.schemas import (
    SearchChunkHit,
    SearchQuestionHit,
    SearchTopicHit,
    UnifiedSearchResponse,
)

router = APIRouter(prefix="/api/v1/search", tags=["search"])


def _clip(text: str, max_len: int = 180) -> str:
    clean = " ".join(text.split())
    if len(clean) <= max_len:
        return clean
    return clean[: max_len - 3].rstrip() + "..."


@router.get("/unified", response_model=UnifiedSearchResponse)
def unified_search(
    request: Request,
    q: str = Query(..., min_length=1, max_length=120),
    chapter_id: int | None = Query(default=None, ge=1, le=15),
    limit: int = Query(default=5, ge=1, le=20),
    db: Session = Depends(get_db),
) -> UnifiedSearchResponse:
    embedder = request.app.state.embedder

    chunk_hits = hybrid_retrieve_chunks(
        db,
        q,
        embedder,
        chapter_id=chapter_id,
        strict_chapter_filter=chapter_id is not None,
        top_k=limit,
        prefer_textbook=True,
    )
    topic_hits = search_topics(db, q, chapter_id=chapter_id, limit=limit)
    question_hits = search_questions(db, q, chapter_id=chapter_id, limit=limit)

    return UnifiedSearchResponse(
        query=q,
        chapter_id=chapter_id,
        textbook_chunks=[
            SearchChunkHit(
                chunk_uid=h.chunk.chunk_uid,
                source_type=h.chunk.source_type,
                book_title=h.chunk.book_title,
                chapter_id=h.chunk.chapter_id,
                section_path=h.chunk.section_path,
                page_no=h.chunk.page_no,
                snippet=_clip(h.chunk.content, 200),
                score=h.score,
            )
            for h in chunk_hits
        ],
        topics=[
            SearchTopicHit(
                topic_id=t.topic.id,
                chapter_id=t.topic.chapter_id,
                chapter_name=t.chapter_name,
                name=t.topic.name,
                importance=t.topic.importance,
                cheat_sheet_excerpt=_clip(t.topic.cheat_sheet_md or "", 160),
                score=t.score,
            )
            for t in topic_hits
        ],
        questions=[
            SearchQuestionHit(
                uid=qh.question.uid,
                chapter_id=qh.question.chapter_id,
                topic_name=qh.question.topic_name,
                exam_session=qh.question.exam_session,
                exam_no=qh.question.exam_no,
                is_multi_blank=qh.question.is_multi_blank,
                shared_stem_excerpt=_clip(qh.question.shared_stem, 180),
                score=qh.score,
            )
            for qh in question_hits
        ],
    )
