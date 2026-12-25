"""Command-line entry point for the softexam-pass PDF-to-JSON ETL pipeline."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from softexam_etl.config import (
    P0_CHAPTER_IDS,
    ETLSettings,
    load_settings,
    resolve_chapter_sources,
)
from softexam_etl.dedup import deduplicate_and_audit
from softexam_etl.packager import (
    build_packs_and_manifest,
    validate_packs_directory,
    write_etl_report,
)
from softexam_etl.parsers.analysis_aligner import align_analysis_pdf
from softexam_etl.parsers.english_vocab_parser import parse_english_vocab_pdf
from softexam_etl.parsers.note_parser import parse_chapter_notes
from softexam_etl.parsers.ocr import MacOSVisionOCR, OCRBackend, VLMRefinerHook
from softexam_etl.parsers.question_parser import parse_questions_pdf
from softexam_etl.schemas import (
    ChapterAuditReport,
    ChapterBundle,
    ETLReport,
    TopicSummary,
    VocabAuditReport,
    VocabBundle,
)


def run_pipeline(
    chapter_ids: list[int],
    *,
    settings: ETLSettings,
    ocr_backend: OCRBackend | None = None,
    use_ocr_cache: bool = True,
) -> tuple[ETLReport, Path]:
    """Execute the full ETL pipeline for the specified chapters."""
    ocr = ocr_backend or MacOSVisionOCR(settings.cache_dir, use_cache=use_ocr_cache)
    vlm_hook = VLMRefinerHook(
        api_base=settings.vlm_api_base,
        api_key=settings.vlm_api_key,
        model=settings.vlm_model,
    )

    chapter_bundles: list[ChapterBundle] = []
    chapter_reports: list[ChapterAuditReport] = []
    vocab_bundle: VocabBundle | None = None
    vocab_report: VocabAuditReport | None = None

    for ch_id in sorted(set(chapter_ids)):
        sources = resolve_chapter_sources(settings.raw_data_dir, ch_id)
        meta = sources.meta

        if meta.is_vocab_only:
            if sources.note_pdf is None:
                raise FileNotFoundError(f"Missing Chapter 15 PDF in {sources.chapter_dir}")
            print(f"[ch{ch_id:02d}] Parsing {sources.note_pdf.name} (SOP + bilingual vocab)...")
            vocab_bundle, stats = parse_english_vocab_pdf(
                sources.note_pdf,
                ocr_backend=ocr,
                version=settings.chapter_version,
            )
            vocab_report = VocabAuditReport(
                chapter_id=15,
                name=meta.name,
                sop_tips_count=stats["sop_tips_count"],
                sop_steps_count=stats["sop_steps_count"],
                total_cards=stats["total_cards"],
                duplicates_removed=stats["duplicates_removed"],
                pages_processed=stats["pages_processed"],
            )
            print(
                f"  -> {vocab_report.total_cards} vocab cards, "
                f"{vocab_report.sop_tips_count} tips, {vocab_report.sop_steps_count} steps."
            )
            continue

        if sources.questions_pdf is None:
            raise FileNotFoundError(f"Missing questions PDF in {sources.chapter_dir}")

        print(f"[ch{ch_id:02d}] Parsing notes & mindmaps ({sources.note_pdf.name if sources.note_pdf else 'none'})...")
        note_meta = parse_chapter_notes(
            sources.note_pdf,
            chapter_id=ch_id,
            assets_root=settings.assets_dir,
        )

        print(f"[ch{ch_id:02d}] Parsing questions ({sources.questions_pdf.name})...")
        raw_questions, topics, diagram_hashes = parse_questions_pdf(
            sources.questions_pdf,
            chapter_id=ch_id,
            note_meta=note_meta,
            assets_root=settings.assets_dir,
        )

        if sources.analysis_pdf is not None:
            print(f"[ch{ch_id:02d}] Aligning analysis & OCR ({sources.analysis_pdf.name})...")
            aligned_questions = align_analysis_pdf(
                raw_questions,
                sources.analysis_pdf,
                chapter_id=ch_id,
                question_diagram_hashes=diagram_hashes,
                assets_root=settings.assets_dir,
                ocr_backend=ocr,
                vlm_hook=vlm_hook,
            )
        else:
            aligned_questions = raw_questions

        print(f"[ch{ch_id:02d}] Running deduplication & quality audit...")
        audit_res = deduplicate_and_audit(
            aligned_questions,
            chapter_id=ch_id,
            chapter_name=meta.name,
            topic_count=len(topics),
            mindmap_count=len(note_meta.mindmap_urls),
        )

        # Recompute topic counts after exact-duplicate merging
        topic_counts: dict[str, int] = {}
        for q in audit_res.questions:
            topic_counts[q.topic_name] = topic_counts.get(q.topic_name, 0) + 1
        refreshed_topics = [
            TopicSummary(
                name=t.name,
                importance=t.importance,
                question_count=topic_counts.get(t.name, 0),
                sort_order=t.sort_order,
            )
            for t in topics
            if topic_counts.get(t.name, 0) > 0
        ]

        bundle = ChapterBundle(
            chapter_id=ch_id,
            stage_no=meta.stage_no,
            name=meta.name,
            score_label=meta.score_label,
            version=settings.chapter_version,
            mindmap_urls=note_meta.mindmap_urls,
            topics=refreshed_topics,
            questions=audit_res.questions,
        )
        chapter_bundles.append(bundle)
        chapter_reports.append(audit_res.report)
        print(
            f"  -> {audit_res.report.total_questions} questions "
            f"({audit_res.report.topic_count} topics, "
            f"{audit_res.report.multi_blank_count} multi-blank, "
            f"{audit_res.report.published_count} published, "
            f"{audit_res.report.draft_count} draft)."
        )

    print("[pack] Building Gzip static packs & manifest.json...")
    manifest, _ = build_packs_and_manifest(
        chapter_bundles,
        vocab_bundle,
        settings=settings,
    )

    report = ETLReport(
        global_version=manifest.globalVersion,
        chapters_processed=sorted(set(chapter_ids)),
        chapter_reports=chapter_reports,
        vocab_report=vocab_report,
    )
    report_path = write_etl_report(report, settings.reports_dir)
    print(f"[done] Report written to {report_path}")
    return report, report_path


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="softexam-etl",
        description="softexam-pass offline PDF-to-JSON ETL, OCR, dedup, and static pack CLI.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_cmd = subparsers.add_parser("run", help="Run PDF ETL and build Gzip packs.")
    run_cmd.add_argument(
        "--chapters",
        type=int,
        nargs="+",
        default=list(P0_CHAPTER_IDS),
        help="Chapter IDs (1..15) to process. Default: 4 10 15 (P0 chapters).",
    )
    run_cmd.add_argument("--raw-dir", type=Path, default=None, help="Override RAW_DATA_DIR.")
    run_cmd.add_argument("--out-dir", type=Path, default=None, help="Override PROCESSED_DATA_DIR.")
    run_cmd.add_argument("--version", type=str, default=None, help="Override globalVersion.")
    run_cmd.add_argument("--chapter-version", type=int, default=None, help="Override chapter version.")
    run_cmd.add_argument(
        "--no-ocr-cache",
        action="store_true",
        help="Disable disk OCR cache and re-run Vision OCR.",
    )

    val_cmd = subparsers.add_parser("validate", help="Validate manifest.json and .json.gz packs.")
    val_cmd.add_argument(
        "--packs-dir",
        type=Path,
        default=None,
        help="Directory containing manifest.json and .json.gz packs.",
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_arg_parser()
    args = parser.parse_args(argv)

    if args.command == "run":
        settings = load_settings(
            raw_dir_override=args.raw_dir,
            out_dir_override=args.out_dir,
            global_version_override=args.version,
            chapter_version_override=args.chapter_version,
        )
        run_pipeline(
            args.chapters,
            settings=settings,
            use_ocr_cache=not args.no_ocr_cache,
        )
        return 0

    if args.command == "validate":
        settings = load_settings()
        packs_dir = args.packs_dir or settings.packs_dir
        errors = validate_packs_directory(packs_dir)
        if errors:
            for err in errors:
                print(f"[ERROR] {err}", file=sys.stderr)
            return 1
        print(f"[OK] All packs and SHA-256 checksums verified in {packs_dir}")
        return 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
