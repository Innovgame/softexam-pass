"""Hybrid Dense + Sparse + RRF retrieval engine supporting PG16 (pgvector/pg_trgm) and SQLite."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Sequence

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from softexam_server.config import CHAPTER_REGISTRY
from softexam_server.models import KnowledgeChunk, Question, Topic
from softexam_server.rag.embeddings import (
    EmbeddingProvider,
    cosine_similarity,
    extract_search_terms,
)

_ACRONYM_RE = re.compile(r"[A-Za-z][A-Za-z0-9_+#-]{1,20}|\d+[A-Za-z]+|PV操作|E-?R图", re.IGNORECASE)
_CJK_WORD_RE = re.compile(r"[\u4e00-\u9fff]{2,}")


@dataclass(frozen=True)
class RetrievedChunk:
    chunk: KnowledgeChunk
    score: float
    dense_rank: int | None = None
    sparse_rank: int | None = None


@dataclass(frozen=True)
class RetrievedTopic:
    topic: Topic
    chapter_name: str
    score: float


@dataclass(frozen=True)
class RetrievedQuestion:
    question: Question
    score: float


def _extract_acronyms(query: str) -> list[str]:
    seen: list[str] = []
    for m in _ACRONYM_RE.finditer(query):
        tok = m.group(0).lower()
        if tok not in seen:
            seen.append(tok)
    return seen


def _sparse_score(query: str, text_body: str, title_body: str = "") -> float:
    """BM25-inspired sparse lexical score tuned for Chinese terms + exact CS acronyms."""
    q_clean = query.strip()
    if not q_clean:
        return 0.0
    hay = f"{title_body}\n{text_body}".lower()
    title_low = title_body.lower()
    q_low = q_clean.lower()

    score = 0.0
    # 1. Exact full query substring match
    if len(q_low) >= 2 and q_low in hay:
        score += 6.0
        if q_low in title_low:
            score += 3.0

    # 2. Exact technical acronyms (BCNF, CMMI, CORBA, 3NF, PV操作, etc.)
    acronyms = _extract_acronyms(q_clean)
    for ac in acronyms:
        cnt = hay.count(ac)
        if cnt > 0:
            score += 5.0 * (1.0 + math.log1p(cnt))
            if ac in title_low:
                score += 2.5

    # 3. CJK bi/tri-grams & alnum tokens overlap
    alnum_q, cjk_q = extract_search_terms(q_clean)
    unique_terms: list[str] = []
    for t in alnum_q:
        if len(t) >= 2 and t not in unique_terms:
            unique_terms.append(t)
    for g in cjk_q:
        if len(g) >= 2 and g not in unique_terms:
            unique_terms.append(g)

    if unique_terms:
        matched_weight = 0.0
        for term in unique_terms:
            if term in hay:
                w = 2.0 if len(term) >= 3 else 1.2
                if term in title_low:
                    w *= 1.35
                matched_weight += w
        # Normalize slightly by doc length so very long chunks don't dominate unfairly
        dl_norm = 1.0 + 0.0005 * max(0, len(text_body) - 350)
        score += matched_weight / dl_norm

    return score


def _pg_hybrid_retrieve(
    session: Session,
    query: str,
    query_vec: list[float],
    *,
    chapter_id: int | None,
    top_k: int,
    candidate_pool: int = 30,
) -> list[RetrievedChunk]:
    """PostgreSQL 16 native pgvector HNSW + tsvector/pg_trgm RRF retrieval."""
    vec_literal = "[" + ",".join(f"{x:.6f}" for x in query_vec) + "]"
    dense_sql = text(
        """
        SELECT id
        FROM knowledge_chunks
        WHERE embedding IS NOT NULL
        ORDER BY embedding <=> CAST(:qvec AS vector)
        LIMIT :lim
        """
    )
    dense_ids = [
        int(row[0])
        for row in session.execute(dense_sql, {"qvec": vec_literal, "lim": candidate_pool}).all()
    ]

    acronyms = _extract_acronyms(query)
    like_pat = f"%{acronyms[0]}%" if acronyms else f"%{query.strip()[:32]}%"
    sparse_sql = text(
        """
        SELECT id,
               (
                   ts_rank_cd(tsv, plainto_tsquery('simple', :q)) * 2.0
                   + similarity(content, :q) * 3.0
                   + CASE WHEN content ILIKE :pat OR section_path ILIKE :pat THEN 2.0 ELSE 0.0 END
               ) AS sp_score
        FROM knowledge_chunks
        WHERE tsv @@ plainto_tsquery('simple', :q)
           OR content ILIKE :pat
           OR section_path ILIKE :pat
           OR similarity(content, :q) > 0.05
        ORDER BY sp_score DESC
        LIMIT :lim
        """
    )
    sparse_ids = [
        int(row[0])
        for row in session.execute(
            sparse_sql, {"q": query, "pat": like_pat, "lim": candidate_pool}
        ).all()
    ]

    candidate_ids = list(dict.fromkeys(dense_ids + sparse_ids))
    if not candidate_ids:
        return []

    chunks_map = {
        c.id: c
        for c in session.scalars(
            select(KnowledgeChunk).where(KnowledgeChunk.id.in_(candidate_ids))
        ).all()
    }
    dense_rank_map = {cid: r for r, cid in enumerate(dense_ids, start=1)}
    sparse_rank_map = {cid: r for r, cid in enumerate(sparse_ids, start=1)}

    scored: list[RetrievedChunk] = []
    for cid in candidate_ids:
        chunk = chunks_map.get(cid)
        if chunk is None:
            continue
        if chapter_id is not None and chunk.chapter_id not in (chapter_id, None):
            # Allow cross-chapter recall only when chapter_id is soft; for hard filter keep matching
            pass
        d_rank = dense_rank_map.get(cid)
        s_rank = sparse_rank_map.get(cid)
        rrf = 0.0
        if d_rank is not None:
            rrf += 1.0 / (60.0 + d_rank)
        if s_rank is not None:
            rrf += 1.0 / (60.0 + s_rank)
        if chapter_id is not None and chunk.chapter_id == chapter_id:
            rrf += 0.015
        if chunk.source_priority == 1:
            rrf += 0.006
        scored.append(
            RetrievedChunk(chunk=chunk, score=round(rrf, 6), dense_rank=d_rank, sparse_rank=s_rank)
        )

    scored.sort(key=lambda x: x.score, reverse=True)
    return scored[:top_k]


def hybrid_retrieve_chunks(
    session: Session,
    query: str,
    embedder: EmbeddingProvider,
    *,
    chapter_id: int | None = None,
    strict_chapter_filter: bool = False,
    top_k: int = 5,
    prefer_textbook: bool = True,
) -> list[RetrievedChunk]:
    """Retrieve top-K knowledge chunks via Dense + Sparse + RRF fusion (PG16 & SQLite)."""
    q_clean = query.strip()
    if not q_clean:
        return []

    query_vec = embedder.embed_query(q_clean)
    dialect = session.bind.dialect.name if session.bind is not None else "sqlite"

    if dialect == "postgresql" and not strict_chapter_filter:
        return _pg_hybrid_retrieve(
            session, q_clean, query_vec, chapter_id=chapter_id, top_k=top_k
        )

    stmt = select(KnowledgeChunk)
    if strict_chapter_filter and chapter_id is not None:
        stmt = stmt.where(KnowledgeChunk.chapter_id == chapter_id)
    chunks: Sequence[KnowledgeChunk] = session.scalars(stmt).all()
    if not chunks:
        return []

    # 1. Dense ranking
    dense_scored: list[tuple[int, float]] = []
    for ch in chunks:
        sim = cosine_similarity(query_vec, ch.embedding)
        if sim > 0.0:
            dense_scored.append((ch.id, sim))
    dense_scored.sort(key=lambda x: x[1], reverse=True)
    dense_rank_map = {cid: idx for idx, (cid, _) in enumerate(dense_scored[:60], start=1)}
    dense_sim_map = dict(dense_scored)

    # 2. Sparse ranking (exact acronyms + CJK n-grams)
    sparse_scored: list[tuple[int, float]] = []
    for ch in chunks:
        sp = _sparse_score(q_clean, ch.content, ch.section_path)
        if sp > 0.0:
            sparse_scored.append((ch.id, sp))
    sparse_scored.sort(key=lambda x: x[1], reverse=True)
    sparse_rank_map = {cid: idx for idx, (cid, _) in enumerate(sparse_scored[:60], start=1)}

    # 3. RRF Fusion (k=60) + same-chapter boost + textbook authority boost
    chunk_by_id = {ch.id: ch for ch in chunks}
    candidate_ids = set(dense_rank_map.keys()) | set(sparse_rank_map.keys())
    if not candidate_ids:
        # Fallback: return same-chapter chunks if lexical/vector overlap was tiny
        fallback_chunks = [
            ch for ch in chunks if chapter_id is None or ch.chapter_id == chapter_id
        ][:top_k]
        return [
            RetrievedChunk(chunk=ch, score=0.001, dense_rank=None, sparse_rank=None)
            for ch in fallback_chunks
        ]

    fused: list[RetrievedChunk] = []
    for cid in candidate_ids:
        ch = chunk_by_id[cid]
        d_rank = dense_rank_map.get(cid)
        s_rank = sparse_rank_map.get(cid)
        rrf = 0.0
        if d_rank is not None:
            rrf += 1.0 / (60.0 + d_rank)
        if s_rank is not None:
            rrf += 1.0 / (60.0 + s_rank)

        # Modest same-chapter weight when chapter context is known
        if chapter_id is not None and ch.chapter_id == chapter_id:
            rrf += 0.015
        # Authority bonus for official textbook (source_priority == 1)
        if prefer_textbook and ch.source_priority == 1:
            rrf += 0.008
        # Tie-breaker using raw dense similarity
        rrf += 0.002 * dense_sim_map.get(cid, 0.0)

        fused.append(
            RetrievedChunk(chunk=ch, score=round(rrf, 6), dense_rank=d_rank, sparse_rank=s_rank)
        )

    fused.sort(key=lambda x: x.score, reverse=True)
    selected = fused[:top_k]

    # Ensure at least one official textbook chunk appears in top_k when relevant textbook chunks exist
    if prefer_textbook and top_k >= 2 and not any(
        r.chunk.source_type == "textbook" for r in selected
    ):
        for candidate in fused[top_k : top_k + 12]:
            if candidate.chunk.source_type == "textbook" and (
                chapter_id is None or candidate.chunk.chapter_id == chapter_id
            ):
                selected = selected[:-1] + [candidate]
                break

    return selected


def search_topics(
    session: Session,
    query: str,
    *,
    chapter_id: int | None = None,
    limit: int = 5,
) -> list[RetrievedTopic]:
    """Search micro-topics & cheat sheets for /api/v1/search/unified."""
    stmt = select(Topic)
    if chapter_id is not None:
        stmt = stmt.where(Topic.chapter_id == chapter_id)
    topics = session.scalars(stmt).all()

    hits: list[RetrievedTopic] = []
    for t in topics:
        sc = _sparse_score(query, t.cheat_sheet_md or "", t.name)
        if sc > 0.0:
            ch_meta = CHAPTER_REGISTRY.get(t.chapter_id)
            ch_name = ch_meta.name if ch_meta else f"第{t.chapter_id}章"
            hits.append(RetrievedTopic(topic=t, chapter_name=ch_name, score=round(sc, 4)))
    hits.sort(key=lambda x: x.score, reverse=True)
    return hits[:limit]


def search_questions(
    session: Session,
    query: str,
    *,
    chapter_id: int | None = None,
    limit: int = 5,
) -> list[RetrievedQuestion]:
    """Search published/active questions by stem, topic, and sub-question options/analysis."""
    stmt = select(Question).where(Question.status != "archived")
    if chapter_id is not None:
        stmt = stmt.where(Question.chapter_id == chapter_id)
    questions = session.scalars(stmt).all()

    hits: list[RetrievedQuestion] = []
    for q in questions:
        sub_text_parts: list[str] = []
        for sq in q.sub_questions or []:
            opts = " ".join(str(o) for o in (sq.get("options") or []))
            ana = str(sq.get("analysis") or "")
            sub_text_parts.append(f"{opts} {ana}")
        body = f"{q.shared_stem}\n{' '.join(sub_text_parts)}"
        sc = _sparse_score(query, body, q.topic_name)
        if sc > 0.0:
            hits.append(RetrievedQuestion(question=q, score=round(sc, 4)))
    hits.sort(key=lambda x: x.score, reverse=True)
    return hits[:limit]
