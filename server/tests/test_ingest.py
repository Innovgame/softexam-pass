"""Unit & integration tests for pack idempotency, notes parser, and textbook TOC/OCR ingester."""

from __future__ import annotations

from pathlib import Path

import pymupdf

from softexam_server.config import resolve_textbook_chapter_id
from softexam_server.ingest.notes_pdf import ingest_merged_notes
from softexam_server.ingest.packs import import_packs_directory
from softexam_server.ingest.textbook_ocr import OCRLine, OCRResult
from softexam_server.ingest.textbook_pdf import (
    ingest_textbook,
    parse_textbook_toc_spans,
    select_textbook_pages,
)
from softexam_server.models import KnowledgeChunk
from softexam_server.rag.embeddings import LocalDeterministicEmbeddingProvider
from sqlalchemy import select


class _MockOCRBackend:
    def __init__(self, text_by_call: str) -> None:
        self.text_by_call = text_by_call
        self.calls = 0

    def recognize_batch(self, items: dict[str, bytes]) -> dict[str, OCRResult]:
        self.calls += 1
        return {
            key: OCRResult(
                lines=[
                    OCRLine(text=self.text_by_call, bbox=(0.05, 0.1, 0.9, 0.2), confidence=0.99)
                ]
            )
            for key in items
        }


def test_pack_importer_is_idempotent(test_env):
    _, app, settings = test_env
    with app.state.db_manager.SessionLocal() as db:
        stats = import_packs_directory(db, settings.packs_dir, channel="production")
        assert stats.questions_inserted == 0
        assert stats.questions_updated == 3
        assert stats.vocab_inserted == 0
        assert stats.vocab_updated == 2


def test_textbook_toc_mapping_and_balanced_page_selection():
    assert resolve_textbook_chapter_id(5, "5.1") == 10
    assert resolve_textbook_chapter_id(9, "9.5") == 4
    assert resolve_textbook_chapter_id(7, "7.1") == 5
    assert resolve_textbook_chapter_id(7, "7.2") == 6
    assert resolve_textbook_chapter_id(7, "7.3") == 7
    assert resolve_textbook_chapter_id(10, "10.3") == 12
    assert resolve_textbook_chapter_id(10, "10.5") == 11
    assert resolve_textbook_chapter_id(3, "3.1") == 13
    assert resolve_textbook_chapter_id(8, "8.4") == 14

    sample_toc = [
        [1, "第5章 软件工程基础知识", 250],
        [2, "5.1 软件工程概述", 250],
        [2, "5.2 软件过程模型", 258],
        [1, "第9章 数据库技术基础", 466],
        [2, "9.1 基本概念", 466],
        [2, "9.2 数据模型", 477],
    ]
    spans = parse_textbook_toc_spans(sample_toc, total_pages=527)
    pages = select_textbook_pages(spans, textbook_chapters=[5, 9], max_pages=16)
    assert len(pages) == 16
    ch5_pages = [p.page_no for p in pages if p.tb_chapter_no == 5]
    ch9_pages = [p.page_no for p in pages if p.tb_chapter_no == 9]
    assert ch5_pages == list(range(250, 258))
    assert ch9_pages == list(range(466, 474))
    assert all(p.mapped_chapter_id == 10 for p in pages if p.tb_chapter_no == 5)
    assert all(p.mapped_chapter_id == 4 for p in pages if p.tb_chapter_no == 9)


def test_ingest_synthetic_notes_and_scanned_textbook_with_mock_ocr(test_env, tmp_path: Path):
    _, app, _ = test_env
    embedder = LocalDeterministicEmbeddingProvider(dim=1024)

    # 1. Create a tiny synthetic merged-notes PDF with embedded text
    notes_pdf = tmp_path / "synthetic_notes.pdf"
    doc = pymupdf.open()
    p1 = doc.new_page()
    p1.insert_text(
        (72, 72),
        "Database(6)\n1.1 ACID\nAtomicity Consistency Isolation Durability are core transaction properties.",
    )
    doc.save(str(notes_pdf))
    doc.close()

    with app.state.db_manager.SessionLocal() as db:
        n_stats = ingest_merged_notes(db, notes_pdf, embedder)
        assert n_stats.pages_processed == 1
        assert n_stats.chunks_inserted >= 1

    # 2. Create a tiny scanned-like textbook PDF (no text layer, with TOC)
    tb_pdf = tmp_path / "synthetic_tb.pdf"
    tb_doc = pymupdf.open()
    tb_doc.new_page()  # blank page -> triggers OCR branch
    tb_doc.new_page()
    tb_doc.set_toc(
        [
            [1, "第9章 数据库技术基础", 1],
            [2, "9.1 基本概念", 1],
            [2, "9.2 数据模型", 2],
        ]
    )
    tb_doc.save(str(tb_pdf))
    tb_doc.close()

    mock_ocr = _MockOCRBackend(
        "关系数据库采用二维表结构表示实体及其联系，并支持三级模式结构以实现数据独立性。"
    )
    with app.state.db_manager.SessionLocal() as db:
        t_stats = ingest_textbook(
            db,
            tb_pdf,
            embedder,
            ocr_cache_dir=tmp_path / "tb_cache",
            textbook_chapters=[9],
            max_pages=2,
            ocr_backend=mock_ocr,
        )
        assert t_stats.pages_selected == 2
        assert t_stats.pages_ocr_processed == 2
        assert t_stats.chunks_inserted == 2
        assert mock_ocr.calls == 1

        # Re-run idempotently -> updates instead of duplicating
        t_stats_2 = ingest_textbook(
            db,
            tb_pdf,
            embedder,
            ocr_cache_dir=tmp_path / "tb_cache",
            textbook_chapters=[9],
            max_pages=2,
            ocr_backend=mock_ocr,
        )
        assert t_stats_2.chunks_inserted == 0
        assert t_stats_2.chunks_updated == 2

        rows = db.scalars(
            select(KnowledgeChunk).where(KnowledgeChunk.chunk_uid.like("tb_ch09_p00%"))
        ).all()
        assert len(rows) == 2
        assert all(r.chapter_id == 4 for r in rows)
