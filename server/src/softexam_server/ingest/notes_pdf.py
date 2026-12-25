"""Full 128-page merged notes PDF parser, chapter mapper, chunker, and RAG ingester."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf
from sqlalchemy import select
from sqlalchemy.orm import Session

from softexam_server.config import CHAPTER_REGISTRY
from softexam_server.models import KnowledgeChunk, Topic
from softexam_server.rag.embeddings import EmbeddingProvider

NOTES_BOOK_TITLE = "软件设计师核心考点笔记（合并页码版）"

# Ordered chapter heading patterns in 软件设计师笔记【合并有页码编号】.pdf
_CHAPTER_HEADER_PATTERNS: list[tuple[int, re.Pattern[str], str]] = [
    (1, re.compile(r"^计算机系统[（(].*分(?:左右)?[）)]"), "计算机系统"),
    (2, re.compile(r"^程序设计语言[（(].*分(?:左右)?[）)]"), "程序设计语言"),
    (3, re.compile(r"^知识产权[（(].*分(?:左右)?[）)]"), "知识产权"),
    (4, re.compile(r"^数据库[（(].*分(?:左右)?[）)]"), "数据库"),
    (5, re.compile(r"^面向对象[（(].*分(?:左右)?[）)]"), "面向对象"),
    (6, re.compile(r"^UML[（(].*分(?:左右)?[）)]", re.IGNORECASE), "UML"),
    (7, re.compile(r"^设计模式[（(].*分(?:左右)?[）)]"), "设计模式"),
    (8, re.compile(r"^操作系统[（(].*分(?:左右)?[）)]"), "操作系统"),
    (9, re.compile(r"^结构化开发[（(].*分(?:左右)?[）)]"), "结构化开发"),
    (10, re.compile(r"^软件工程[（(].*分(?:左右)?[）)]"), "软件工程"),
    (11, re.compile(r"^信息安全[（(].*分(?:左右)?[）)]"), "信息安全"),
    (12, re.compile(r"^计算机网络[（(].*分(?:左右)?[）)]"), "计算机网络"),
    (13, re.compile(r"^数据结构[（(].*分(?:左右)?[）)]"), "数据结构"),
    (14, re.compile(r"^算法[（(].*分(?:左右)?[）)]"), "算法"),
    (15, re.compile(r"^计算机专业英语[（(].*分(?:左右)?[）)]"), "计算机专业英语"),
    # Afternoon appendix pages mapped to closest morning knowledge domain
    (9, re.compile(r"^试题一[（(]数据流图[）)]"), "结构化开发 · 数据流图专题"),
    (4, re.compile(r"^试题二[（(]E-?R图[）)]", re.IGNORECASE), "数据库 · E-R图专题"),
    (6, re.compile(r"^试题三[（(]UML图[）)]", re.IGNORECASE), "UML · 建模专题"),
]

_BOILERPLATE_LINE_RE = re.compile(
    r"^(?:\d+字|\d+/\d+|[0-9a-f]{8,}\.png.*|https?://\S+|●|•|\s*)$"
)
_HEADING_RE = re.compile(
    r"^(?:\d+(?:\.\d+){0,3}\.?\s*\S{2,36}|[一二三四五六七八九十]+、\S{2,30}|[（(]\d+[）)]\S{2,30})$"
)


@dataclass(frozen=True)
class NoteChunkRecord:
    chunk_uid: str
    chapter_id: int
    section_path: str
    page_no: int
    content: str
    content_hash: str


@dataclass
class NotesIngestStats:
    pages_processed: int = 0
    chunks_extracted: int = 0
    chunks_inserted: int = 0
    chunks_updated: int = 0
    topics_enriched: int = 0
    chapter_chunk_counts: dict[int, int] = field(default_factory=dict)


def _clean_page_lines(raw_text: str) -> list[str]:
    lines: list[str] = []
    for raw in raw_text.splitlines():
        ln = re.sub(r"\s+", " ", raw).strip()
        if not ln:
            continue
        if _BOILERPLATE_LINE_RE.match(ln):
            continue
        if ".png&title=" in ln or "%E" in ln:
            continue
        lines.append(ln)
    return lines


def _split_long_block(text: str, max_chars: int = 560, overlap: int = 80) -> list[str]:
    cleaned = text.strip()
    if len(cleaned) <= max_chars:
        return [cleaned] if cleaned else []

    chunks: list[str] = []
    start = 0
    n = len(cleaned)
    while start < n:
        end = min(n, start + max_chars)
        if end < n:
            # Prefer breaking at newline or Chinese sentence boundary
            split_pos = max(
                cleaned.rfind("\n", start + max_chars // 2, end),
                cleaned.rfind("。", start + max_chars // 2, end),
                cleaned.rfind("；", start + max_chars // 2, end),
            )
            if split_pos > start + 120:
                end = split_pos + 1
        part = cleaned[start:end].strip()
        if part:
            chunks.append(part)
        if end >= n:
            break
        start = max(start + 1, end - overlap)
    return chunks


def extract_notes_chunks(
    pdf_path: Path,
    *,
    max_pages: int | None = None,
) -> tuple[int, list[NoteChunkRecord]]:
    """Extract chapter-mapped, page-numbered chunks from the 128-page merged notes PDF."""
    if not pdf_path.is_file():
        raise FileNotFoundError(f"Merged notes PDF not found: {pdf_path}")

    doc = pymupdf.open(str(pdf_path))
    total_pages = len(doc)
    limit = min(total_pages, max_pages) if max_pages else total_pages

    current_chapter_id = 1
    current_chapter_label = CHAPTER_REGISTRY[1].name
    current_heading = ""
    records: list[NoteChunkRecord] = []

    try:
        for page_idx in range(limit):
            page_no = page_idx + 1
            raw_text = doc[page_idx].get_text("text")
            lines = _clean_page_lines(raw_text)
            if not lines:
                continue

            # Detect chapter transitions from top lines on the page
            content_lines: list[str] = []
            for idx, ln in enumerate(lines):
                matched_chapter = False
                if idx < 5:
                    for cid, pat, label in _CHAPTER_HEADER_PATTERNS:
                        if pat.match(ln):
                            current_chapter_id = cid
                            current_chapter_label = label
                            current_heading = ""
                            matched_chapter = True
                            break
                if matched_chapter:
                    continue
                content_lines.append(ln)

            if not content_lines:
                continue

            # Group lines into heading-aware segments within the page
            segments: list[tuple[str, list[str]]] = []
            buf: list[str] = []
            seg_heading = current_heading

            for ln in content_lines:
                is_heading = (
                    len(ln) <= 38
                    and not ln.endswith(("。", "，", "；", "：", "."))
                    and bool(_HEADING_RE.match(ln))
                )
                if is_heading and buf and sum(len(x) for x in buf) >= 120:
                    segments.append((seg_heading, buf))
                    buf = [ln]
                    seg_heading = ln
                    current_heading = ln
                else:
                    if is_heading and not seg_heading:
                        seg_heading = ln
                        current_heading = ln
                    buf.append(ln)

            if buf:
                segments.append((seg_heading, buf))

            chunk_seq = 0
            for heading, seg_lines in segments:
                joined = "\n".join(seg_lines).strip()
                if len(joined) < 20:
                    continue
                sub_parts = _split_long_block(joined, max_chars=560, overlap=80)
                section_path = (
                    f"第{current_chapter_id}章 {current_chapter_label} > {heading}"
                    if heading
                    else f"第{current_chapter_id}章 {current_chapter_label}"
                )
                for part in sub_parts:
                    if len(part) < 15:
                        continue
                    chunk_seq += 1
                    chunk_uid = f"note_p{page_no:03d}_{chunk_seq:02d}"
                    content_hash = hashlib.sha256(part.encode("utf-8")).hexdigest()
                    records.append(
                        NoteChunkRecord(
                            chunk_uid=chunk_uid,
                            chapter_id=current_chapter_id,
                            section_path=section_path[:256],
                            page_no=page_no,
                            content=part,
                            content_hash=content_hash,
                        )
                    )
    finally:
        doc.close()

    return limit, records


def _enrich_topic_cheat_sheets(session: Session, records: list[NoteChunkRecord]) -> int:
    """Populate empty topics.cheat_sheet_md with matching note excerpts for unified search."""
    topics = session.scalars(select(Topic)).all()
    if not topics:
        return 0

    by_chapter: dict[int, list[NoteChunkRecord]] = {}
    for rec in records:
        by_chapter.setdefault(rec.chapter_id, []).append(rec)

    enriched = 0
    for topic in topics:
        if topic.cheat_sheet_md and topic.cheat_sheet_md.strip():
            continue
        candidates = by_chapter.get(topic.chapter_id, [])
        t_key = topic.name.strip().lower()
        if not t_key or not candidates:
            continue
        matched = [
            rec
            for rec in candidates
            if t_key in rec.content.lower() or t_key in rec.section_path.lower()
        ]
        if matched:
            top = matched[0]
            excerpt = top.content[:420].strip()
            topic.cheat_sheet_md = f"【考点速记 · p.{top.page_no}】\n{excerpt}"
            enriched += 1
    return enriched


def ingest_merged_notes(
    session: Session,
    pdf_path: Path,
    embedder: EmbeddingProvider,
    *,
    max_pages: int | None = None,
) -> NotesIngestStats:
    """Parse merged notes PDF, embed chunks, and idempotently upsert into knowledge_chunks."""
    pages_processed, records = extract_notes_chunks(pdf_path, max_pages=max_pages)
    stats = NotesIngestStats(
        pages_processed=pages_processed,
        chunks_extracted=len(records),
    )
    if not records:
        return stats

    embeddings = embedder.embed_texts(
        [f"{r.section_path}\n{r.content}" for r in records]
    )

    existing_map = {
        row.chunk_uid: row
        for row in session.scalars(
            select(KnowledgeChunk).where(KnowledgeChunk.source_type == "chapter_note")
        ).all()
    }

    for rec, emb in zip(records, embeddings):
        stats.chapter_chunk_counts[rec.chapter_id] = (
            stats.chapter_chunk_counts.get(rec.chapter_id, 0) + 1
        )
        existing = existing_map.get(rec.chunk_uid)
        if existing is None:
            session.add(
                KnowledgeChunk(
                    chunk_uid=rec.chunk_uid,
                    source_type="chapter_note",
                    source_priority=2,
                    book_title=NOTES_BOOK_TITLE,
                    chapter_id=rec.chapter_id,
                    section_path=rec.section_path,
                    page_no=rec.page_no,
                    content=rec.content,
                    content_hash=rec.content_hash,
                    embedding=emb,
                )
            )
            stats.chunks_inserted += 1
        else:
            existing.chapter_id = rec.chapter_id
            existing.section_path = rec.section_path
            existing.page_no = rec.page_no
            existing.content = rec.content
            existing.content_hash = rec.content_hash
            existing.embedding = emb
            stats.chunks_updated += 1

    stats.topics_enriched = _enrich_topic_cheat_sheets(session, records)
    session.commit()
    return stats
