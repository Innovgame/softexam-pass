"""Resumable 84-TOC scanned textbook slicer, OCR runner, chunker, and RAG ingester."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf
from sqlalchemy import select
from sqlalchemy.orm import Session

from softexam_server.config import resolve_textbook_chapter_id
from softexam_server.ingest.textbook_ocr import OCRBackend, TextbookVisionOCR
from softexam_server.models import KnowledgeChunk
from softexam_server.rag.embeddings import EmbeddingProvider

TEXTBOOK_TITLE = "软件设计师教程（第5版）"

_TB_CHAPTER_RE = re.compile(r"^第(\d+)章\s*(.+)$")
_TB_SECTION_RE = re.compile(r"^(\d+\.\d+(?:\.\d+)?)\s*(.+)$")
_PAGE_HEADER_FOOTER_RE = re.compile(
    r"^(?:·\s*\d+\s*·|\d+|第\d+章\s+\S+|软件设计师教程(?:（第5版）)?)$"
)


@dataclass(frozen=True)
class TextbookSectionSpan:
    """Single TOC-derived page range in the official 687-page textbook."""

    tb_chapter_no: int
    tb_chapter_title: str
    section_prefix: str
    section_title: str
    start_page: int  # 1-based inclusive
    end_page: int    # 1-based inclusive
    mapped_chapter_id: int

    @property
    def section_path(self) -> str:
        if self.section_title:
            return f"第{self.tb_chapter_no}章 {self.tb_chapter_title} > {self.section_title}"
        return f"第{self.tb_chapter_no}章 {self.tb_chapter_title}"


@dataclass(frozen=True)
class TextbookPageMeta:
    page_no: int
    tb_chapter_no: int
    mapped_chapter_id: int
    section_path: str


@dataclass
class TextbookIngestStats:
    toc_entries_parsed: int = 0
    pages_selected: int = 0
    pages_ocr_processed: int = 0
    ocr_cache_hits: int = 0
    ocr_cache_misses: int = 0
    chunks_inserted: int = 0
    chunks_updated: int = 0
    chapter_chunk_counts: dict[int, int] = field(default_factory=dict)
    page_ranges_by_tb_chapter: dict[int, list[int]] = field(default_factory=dict)


def parse_textbook_toc_spans(
    toc: list[list[object]], total_pages: int
) -> list[TextbookSectionSpan]:
    """Convert raw PyMuPDF TOC entries into non-overlapping chapter/section page spans."""
    entries: list[tuple[int, str, int]] = []
    for item in toc:
        if len(item) >= 3:
            entries.append((int(item[0]), str(item[1]).strip(), int(item[2])))

    raw_spans: list[tuple[int, str, str, str, int, int]] = []
    current_tb_ch: int | None = None
    current_tb_title = ""

    for idx, (level, title, start_page) in enumerate(entries):
        if level == 1:
            m = _TB_CHAPTER_RE.match(title)
            if m:
                current_tb_ch = int(m.group(1))
                current_tb_title = m.group(2).strip()
            else:
                current_tb_ch = None
                current_tb_title = ""
            continue

        if level == 2 and current_tb_ch is not None:
            sec_m = _TB_SECTION_RE.match(title)
            sec_prefix = sec_m.group(1) if sec_m else ""
            # Determine end_page from the next TOC item
            next_start = total_pages + 1
            for nxt_level, _nxt_title, nxt_page in entries[idx + 1 :]:
                if nxt_page >= start_page:
                    next_start = nxt_page
                    break
            end_page = max(start_page, min(total_pages, next_start - 1))
            if idx + 1 < len(entries) and int(entries[idx + 1][2]) == start_page:
                end_page = start_page
            raw_spans.append(
                (current_tb_ch, current_tb_title, sec_prefix, title, start_page, end_page)
            )

    spans: list[TextbookSectionSpan] = []
    for tb_ch, tb_title, sec_prefix, sec_title, s_page, e_page in raw_spans:
        mapped = resolve_textbook_chapter_id(tb_ch, sec_prefix)
        if mapped is None:
            continue
        spans.append(
            TextbookSectionSpan(
                tb_chapter_no=tb_ch,
                tb_chapter_title=tb_title,
                section_prefix=sec_prefix,
                section_title=sec_title,
                start_page=s_page,
                end_page=e_page,
                mapped_chapter_id=mapped,
            )
        )
    return spans


def select_textbook_pages(
    spans: list[TextbookSectionSpan],
    *,
    textbook_chapters: list[int] | None = None,
    max_pages: int | None = None,
) -> list[TextbookPageMeta]:
    """Select ordered pages across requested textbook chapters, balanced when max_pages is set."""
    chapter_filter = set(textbook_chapters) if textbook_chapters else None

    # Build page -> meta mapping per textbook chapter
    by_tb_chapter: dict[int, list[TextbookPageMeta]] = {}
    seen_pages: set[int] = set()
    for span in spans:
        if chapter_filter is not None and span.tb_chapter_no not in chapter_filter:
            continue
        for pno in range(span.start_page, span.end_page + 1):
            if pno in seen_pages:
                continue
            seen_pages.add(pno)
            by_tb_chapter.setdefault(span.tb_chapter_no, []).append(
                TextbookPageMeta(
                    page_no=pno,
                    tb_chapter_no=span.tb_chapter_no,
                    mapped_chapter_id=span.mapped_chapter_id,
                    section_path=span.section_path,
                )
            )

    ordered_chapters = sorted(by_tb_chapter.keys())
    if not ordered_chapters:
        return []

    if max_pages is None:
        out: list[TextbookPageMeta] = []
        for ch in ordered_chapters:
            out.extend(by_tb_chapter[ch])
        return out

    # Distribute max_pages evenly across requested chapters (e.g. 16 pages across [5, 9] -> 8 + 8)
    per_ch = max(1, max_pages // len(ordered_chapters))
    remainder = max_pages - per_ch * len(ordered_chapters)
    selected: list[TextbookPageMeta] = []
    for idx, ch in enumerate(ordered_chapters):
        quota = per_ch + (1 if idx < remainder else 0)
        selected.extend(by_tb_chapter[ch][:quota])
    return selected[:max_pages]


def _clean_ocr_page_text(raw_text: str) -> str:
    cleaned_lines: list[str] = []
    for raw in raw_text.splitlines():
        ln = re.sub(r"\s+", " ", raw).strip()
        if not ln:
            continue
        if _PAGE_HEADER_FOOTER_RE.match(ln):
            continue
        if len(ln) <= 2 and ln.isdigit():
            continue
        cleaned_lines.append(ln)
    return "\n".join(cleaned_lines)


def _chunk_textbook_page(text: str, max_chars: int = 580, overlap: int = 80) -> list[str]:
    text = text.strip()
    if len(text) < 25:
        return []
    if len(text) <= max_chars:
        return [text]

    chunks: list[str] = []
    start = 0
    n = len(text)
    while start < n:
        end = min(n, start + max_chars)
        if end < n:
            cut = max(
                text.rfind("\n", start + max_chars // 2, end),
                text.rfind("。", start + max_chars // 2, end),
                text.rfind("；", start + max_chars // 2, end),
            )
            if cut > start + 150:
                end = cut + 1
        part = text[start:end].strip()
        if len(part) >= 20:
            chunks.append(part)
        if end >= n:
            break
        start = max(start + 1, end - overlap)
    return chunks


def ingest_textbook(
    session: Session,
    pdf_path: Path,
    embedder: EmbeddingProvider,
    *,
    ocr_cache_dir: Path,
    textbook_chapters: list[int] | None = None,
    max_pages: int | None = None,
    dpi: int = 200,
    batch_size: int = 16,
    ocr_backend: OCRBackend | None = None,
) -> TextbookIngestStats:
    """Slice textbook via PDF TOC, run resumable Vision OCR, chunk, embed, and upsert to DB."""
    if not pdf_path.is_file():
        raise FileNotFoundError(f"Textbook PDF not found: {pdf_path}")

    doc = pymupdf.open(str(pdf_path))
    stats = TextbookIngestStats()
    page_texts: dict[int, str] = {}

    try:
        toc = doc.get_toc()
        spans = parse_textbook_toc_spans(toc, len(doc))
        stats.toc_entries_parsed = len(toc)

        pages = select_textbook_pages(
            spans,
            textbook_chapters=textbook_chapters,
            max_pages=max_pages,
        )
        stats.pages_selected = len(pages)
        if not pages:
            return stats

        zoom = dpi / 72.0
        matrix = pymupdf.Matrix(zoom, zoom)
        backend: OCRBackend = ocr_backend or TextbookVisionOCR(
            cache_dir=ocr_cache_dir, batch_size=max(1, batch_size)
        )
        stride = max(1, batch_size)
        total_batches = (len(pages) + stride - 1) // stride

        # Stream pages in bounded batches so full 687-page OCR stays low-memory and resumable
        for b_idx, start in enumerate(range(0, len(pages), stride), start=1):
            batch_pages = pages[start : start + stride]
            ocr_inputs: dict[str, bytes] = {}
            hash_to_pages: dict[str, list[TextbookPageMeta]] = {}

            for pm in batch_pages:
                page = doc[pm.page_no - 1]
                embedded = page.get_text("text").strip()
                if len(embedded) >= 80:
                    page_texts[pm.page_no] = embedded
                    continue
                pix = page.get_pixmap(matrix=matrix, alpha=False)
                png_bytes = pix.tobytes("png")
                img_hash = hashlib.sha256(png_bytes).hexdigest()
                hash_to_pages.setdefault(img_hash, []).append(pm)
                ocr_inputs.setdefault(img_hash, png_bytes)

            if ocr_inputs:
                ocr_results = backend.recognize_batch(ocr_inputs)
                if isinstance(backend, TextbookVisionOCR):
                    stats.ocr_cache_hits += backend.last_cache_hits
                    stats.ocr_cache_misses += backend.last_cache_misses
                for key, res in ocr_results.items():
                    for pm in hash_to_pages[key]:
                        page_texts[pm.page_no] = res.full_text
                        stats.pages_ocr_processed += 1

            if total_batches > 1 and (b_idx == 1 or b_idx == total_batches or b_idx % 5 == 0):
                print(
                    f"[textbook-ocr] batch {b_idx}/{total_batches} "
                    f"(pages {batch_pages[0].page_no}-{batch_pages[-1].page_no}, "
                    f"hits={stats.ocr_cache_hits}, misses={stats.ocr_cache_misses})",
                    flush=True,
                )
    finally:
        doc.close()

    # Chunk and embed all recognized pages
    chunk_rows: list[tuple[str, TextbookPageMeta, str, str]] = []
    for pm in pages:
        raw_txt = page_texts.get(pm.page_no, "")
        cleaned = _clean_ocr_page_text(raw_txt)
        parts = _chunk_textbook_page(cleaned)
        stats.page_ranges_by_tb_chapter.setdefault(pm.tb_chapter_no, []).append(pm.page_no)
        for idx, part in enumerate(parts, start=1):
            chunk_uid = f"tb_ch{pm.tb_chapter_no:02d}_p{pm.page_no:03d}_{idx:02d}"
            content_hash = hashlib.sha256(part.encode("utf-8")).hexdigest()
            chunk_rows.append((chunk_uid, pm, part, content_hash))

    if not chunk_rows:
        return stats

    embeddings = embedder.embed_texts(
        [f"{pm.section_path}\n{part}" for _, pm, part, _ in chunk_rows]
    )

    existing_map = {
        row.chunk_uid: row
        for row in session.scalars(
            select(KnowledgeChunk).where(KnowledgeChunk.source_type == "textbook")
        ).all()
    }

    for (chunk_uid, pm, part, content_hash), emb in zip(chunk_rows, embeddings):
        stats.chapter_chunk_counts[pm.mapped_chapter_id] = (
            stats.chapter_chunk_counts.get(pm.mapped_chapter_id, 0) + 1
        )
        existing = existing_map.get(chunk_uid)
        if existing is None:
            session.add(
                KnowledgeChunk(
                    chunk_uid=chunk_uid,
                    source_type="textbook",
                    source_priority=1,
                    book_title=TEXTBOOK_TITLE,
                    chapter_id=pm.mapped_chapter_id,
                    section_path=pm.section_path[:256],
                    page_no=pm.page_no,
                    content=part,
                    content_hash=content_hash,
                    embedding=emb,
                )
            )
            stats.chunks_inserted += 1
        else:
            existing.chapter_id = pm.mapped_chapter_id
            existing.section_path = pm.section_path[:256]
            existing.page_no = pm.page_no
            existing.content = part
            existing.content_hash = content_hash
            existing.embedding = emb
            stats.chunks_updated += 1

    session.commit()
    return stats
