"""CLI entrypoint `softexam-server` for DB init, data ingestion, and API serving."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import uvicorn

from softexam_server.config import get_settings
from softexam_server.db import DatabaseManager, init_database
from softexam_server.ingest.notes_pdf import ingest_merged_notes
from softexam_server.ingest.packs import import_packs_directory
from softexam_server.ingest.textbook_pdf import ingest_textbook
from softexam_server.jobs.reminders import run_ebbinghaus_reminders
from softexam_server.rag.embeddings import build_embedding_provider


def _parse_int_csv(raw: str | None) -> list[int] | None:
    if not raw:
        return None
    out: list[int] = []
    for part in raw.split(","):
        cleaned = part.strip()
        if cleaned:
            out.append(int(cleaned))
    return out or None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="softexam-server",
        description="softexam-pass backend administration & RAG ingestion CLI",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init-db", help="Create database tables and seed 1..15 chapters")

    p_packs = sub.add_parser(
        "import-packs", help="Idempotently import Step 1 ETL packs (chXX, vocab, manifest.json)"
    )
    p_packs.add_argument("--packs-dir", type=Path, default=None, help="Override PACKS_DIR")
    p_packs.add_argument(
        "--channel",
        choices=["production", "canary"],
        default="production",
        help="Target publish channel for manifest.json",
    )

    p_notes = sub.add_parser(
        "ingest-notes",
        help="Parse and ingest the 128-page merged notes PDF into knowledge_chunks",
    )
    p_notes.add_argument("--pdf", type=Path, default=None, help="Override MERGED_NOTES_PDF_PATH")
    p_notes.add_argument("--max-pages", type=int, default=None, help="Optional page limit")

    p_tb = sub.add_parser(
        "ingest-textbook",
        help="Resumable 84-TOC scanned textbook OCR + chunking + RAG ingestion",
    )
    p_tb.add_argument("--pdf", type=Path, default=None, help="Override TEXTBOOK_PDF_PATH")
    p_tb.add_argument(
        "--textbook-chapters",
        type=str,
        default=None,
        help="Comma-separated official textbook chapter numbers (1..12), e.g. '5,9'",
    )
    p_tb.add_argument(
        "--max-pages",
        type=int,
        default=None,
        help="Maximum total pages to process (distributed evenly across selected chapters)",
    )
    p_tb.add_argument("--dpi", type=int, default=200, help="Render DPI for scanned pages")
    p_tb.add_argument(
        "--batch-size",
        type=int,
        default=16,
        help="Pages per Vision OCR batch (default 16, cached per batch for safe resume)",
    )

    p_rem = sub.add_parser(
        "send-reminders",
        help="Daily 20:00 Ebbinghaus WeChat subscription recall job (defaults to --dry-run)",
    )
    p_rem.add_argument(
        "--dry-run",
        action="store_true",
        default=True,
        help="Safe preview mode (default): list candidates without calling WeChat or decrementing quota",
    )
    p_rem.add_argument(
        "--live",
        action="store_true",
        default=False,
        help="Actually call WeChat subscribe/send API and decrement quotas (requires WX_APPID/WX_SECRET)",
    )
    p_rem.add_argument(
        "--template-id",
        type=str,
        default=None,
        help="Optional override for WX_SUBSCRIBE_TEMPLATE_ID",
    )

    p_serve = sub.add_parser("serve", help="Run Uvicorn FastAPI development server")
    p_serve.add_argument("--host", type=str, default=None)
    p_serve.add_argument("--port", type=int, default=None)
    p_serve.add_argument("--reload", action="store_true")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    settings = get_settings()

    if args.command == "serve":
        uvicorn.run(
            "softexam_server.main:app",
            host=args.host or settings.app_host,
            port=args.port or settings.app_port,
            reload=args.reload,
        )
        return 0

    db_manager = DatabaseManager(settings)
    try:
        if args.command == "init-db":
            seeded = init_database(db_manager.engine)
            print(
                json.dumps(
                    {
                        "command": "init-db",
                        "database": db_manager.engine.dialect.name,
                        "url": settings.resolved_database_url,
                        "chapters_seeded": seeded,
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 0

        # Ensure schema exists before ingestion commands
        init_database(db_manager.engine)

        if args.command == "import-packs":
            packs_dir = args.packs_dir or settings.packs_dir
            with db_manager.SessionLocal() as session:
                stats = import_packs_directory(session, packs_dir, channel=args.channel)
            print(
                json.dumps(
                    {
                        "command": "import-packs",
                        "packs_dir": str(packs_dir),
                        "channel": args.channel,
                        "chapters_imported": stats.chapters_imported,
                        "topics_upserted": stats.topics_upserted,
                        "questions_inserted": stats.questions_inserted,
                        "questions_updated": stats.questions_updated,
                        "vocab_inserted": stats.vocab_inserted,
                        "vocab_updated": stats.vocab_updated,
                        "release_version": stats.release_version,
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 0

        if args.command == "send-reminders":
            with db_manager.SessionLocal() as session:
                report = run_ebbinghaus_reminders(
                    session,
                    settings,
                    live=bool(args.live),
                    template_id_override=args.template_id,
                )
            print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
            return 0

        embedder = build_embedding_provider(settings)

        if args.command == "ingest-notes":
            pdf_path = args.pdf or settings.merged_notes_pdf_path
            with db_manager.SessionLocal() as session:
                stats = ingest_merged_notes(
                    session, pdf_path, embedder, max_pages=args.max_pages
                )
            print(
                json.dumps(
                    {
                        "command": "ingest-notes",
                        "pdf": str(pdf_path),
                        "pages_processed": stats.pages_processed,
                        "chunks_extracted": stats.chunks_extracted,
                        "chunks_inserted": stats.chunks_inserted,
                        "chunks_updated": stats.chunks_updated,
                        "topics_enriched": stats.topics_enriched,
                        "chapter_chunk_counts": stats.chapter_chunk_counts,
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 0

        if args.command == "ingest-textbook":
            pdf_path = args.pdf or settings.textbook_pdf_path
            tb_chapters = _parse_int_csv(args.textbook_chapters)
            with db_manager.SessionLocal() as session:
                stats = ingest_textbook(
                    session,
                    pdf_path,
                    embedder,
                    ocr_cache_dir=settings.textbook_ocr_cache_dir,
                    textbook_chapters=tb_chapters,
                    max_pages=args.max_pages,
                    dpi=args.dpi,
                    batch_size=args.batch_size,
                )
            print(
                json.dumps(
                    {
                        "command": "ingest-textbook",
                        "pdf": str(pdf_path),
                        "toc_entries_parsed": stats.toc_entries_parsed,
                        "pages_selected": stats.pages_selected,
                        "pages_ocr_processed": stats.pages_ocr_processed,
                        "ocr_cache_hits": stats.ocr_cache_hits,
                        "ocr_cache_misses": stats.ocr_cache_misses,
                        "chunks_inserted": stats.chunks_inserted,
                        "chunks_updated": stats.chunks_updated,
                        "chapter_chunk_counts": stats.chapter_chunk_counts,
                        "page_ranges_by_tb_chapter": {
                            str(k): [min(v), max(v), len(v)]
                            for k, v in stats.page_ranges_by_tb_chapter.items()
                            if v
                        },
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 0
    finally:
        db_manager.dispose()

    return 1


if __name__ == "__main__":
    sys.exit(main())
