"""Static Gzip pack builder, SHA-256 checksum writer, and manifest/report exporter."""

from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path

from softexam_etl.config import ETLSettings
from softexam_etl.schemas import (
    ChapterBundle,
    ETLReport,
    ManifestChapterEntry,
    ManifestVocabEntry,
    SyncManifest,
    VocabBundle,
)


def write_gzip_json(payload_json: str, out_path: Path) -> tuple[str, int]:
    """Deterministically gzip a JSON string (mtime=0) and return `(sha256_hex, size_bytes)`."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    raw_bytes = payload_json.encode("utf-8")
    compressed = gzip.compress(raw_bytes, compresslevel=9, mtime=0)
    out_path.write_bytes(compressed)
    sha256_hex = hashlib.sha256(compressed).hexdigest()
    return sha256_hex, len(compressed)


def read_gzip_json(pack_path: Path) -> dict[str, object]:
    """Read and decode a `.json.gz` pack back into a Python dict."""
    raw = gzip.decompress(pack_path.read_bytes())
    return json.loads(raw.decode("utf-8"))


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest of a file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_packs_and_manifest(
    chapter_bundles: list[ChapterBundle],
    vocab_bundle: VocabBundle | None,
    *,
    settings: ETLSettings,
    release_notes: str = "",
) -> tuple[SyncManifest, list[Path]]:
    """Serialize pretty JSONs, build `.json.gz` packs, and emit `manifest.json`."""
    settings.chapters_dir.mkdir(parents=True, exist_ok=True)
    settings.packs_dir.mkdir(parents=True, exist_ok=True)

    written_files: list[Path] = []
    manifest_chapters: list[ManifestChapterEntry] = []

    # Sort chapters strictly by 1..15 golden order
    for bundle in sorted(chapter_bundles, key=lambda b: b.chapter_id):
        pretty_path = settings.chapters_dir / f"ch{bundle.chapter_id:02d}.json"
        pretty_json = bundle.model_dump_json(indent=2)
        pretty_path.write_text(pretty_json, encoding="utf-8")
        written_files.append(pretty_path)

        compact_json = bundle.model_dump_json()
        pack_name = f"ch{bundle.chapter_id:02d}_v{bundle.version}.json.gz"
        pack_path = settings.packs_dir / pack_name
        digest, size_bytes = write_gzip_json(compact_json, pack_path)
        written_files.append(pack_path)

        published_cnt = sum(1 for q in bundle.questions if q.status == "published")
        draft_cnt = sum(1 for q in bundle.questions if q.status == "draft")

        manifest_chapters.append(
            ManifestChapterEntry(
                chapterId=bundle.chapter_id,
                name=bundle.name,
                stageNo=bundle.stage_no,
                version=bundle.version,
                questionCount=len(bundle.questions),
                publishedCount=published_cnt,
                draftCount=draft_cnt,
                sha256=digest,
                sizeBytes=size_bytes,
                bundleUrl=f"{settings.cdn_base_url}/packs/{pack_name}",
            )
        )

    manifest_vocab: ManifestVocabEntry | None = None
    if vocab_bundle is not None:
        pretty_vocab_path = settings.chapters_dir / "vocab.json"
        pretty_vocab_path.write_text(vocab_bundle.model_dump_json(indent=2), encoding="utf-8")
        written_files.append(pretty_vocab_path)

        pack_name = f"vocab_v{vocab_bundle.version}.json.gz"
        pack_path = settings.packs_dir / pack_name
        digest, size_bytes = write_gzip_json(vocab_bundle.model_dump_json(), pack_path)
        written_files.append(pack_path)

        manifest_vocab = ManifestVocabEntry(
            version=vocab_bundle.version,
            cardCount=len(vocab_bundle.cards),
            sha256=digest,
            sizeBytes=size_bytes,
            bundleUrl=f"{settings.cdn_base_url}/packs/{pack_name}",
        )

    manifest = SyncManifest(
        globalVersion=settings.global_version,
        minClientVersion=settings.min_client_version,
        releaseNotes=release_notes
        or f"ETL static packs built for chapters {[c.chapterId for c in manifest_chapters]}",
        chapters=manifest_chapters,
        vocab=manifest_vocab,
    )
    manifest_path = settings.packs_dir / "manifest.json"
    manifest_path.write_text(manifest.model_dump_json(indent=2), encoding="utf-8")
    written_files.append(manifest_path)

    return manifest, written_files


def write_etl_report(report: ETLReport, reports_dir: Path) -> Path:
    """Write `etl_report.json` into `data/processed/reports/`."""
    reports_dir.mkdir(parents=True, exist_ok=True)
    out = reports_dir / "etl_report.json"
    out.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    return out


def validate_packs_directory(packs_dir: Path) -> list[str]:
    """Verify `manifest.json`, SHA-256 checksums, and Pydantic roundtrip of every `.json.gz` pack."""
    errors: list[str] = []
    manifest_path = packs_dir / "manifest.json"
    if not manifest_path.is_file():
        return [f"Missing manifest.json in {packs_dir}"]

    manifest = SyncManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))

    for entry in manifest.chapters:
        pack_name = f"ch{entry.chapterId:02d}_v{entry.version}.json.gz"
        pack_path = packs_dir / pack_name
        if not pack_path.is_file():
            errors.append(f"Missing chapter pack: {pack_path}")
            continue
        actual_sha = sha256_file(pack_path)
        if actual_sha != entry.sha256:
            errors.append(f"SHA-256 mismatch for {pack_name}: {actual_sha} != {entry.sha256}")
            continue
        bundle = ChapterBundle.model_validate(read_gzip_json(pack_path))
        if len(bundle.questions) != entry.questionCount:
            errors.append(
                f"Question count mismatch for {pack_name}: {len(bundle.questions)} != {entry.questionCount}"
            )

    if manifest.vocab is not None:
        pack_name = f"vocab_v{manifest.vocab.version}.json.gz"
        pack_path = packs_dir / pack_name
        if not pack_path.is_file():
            errors.append(f"Missing vocab pack: {pack_path}")
        else:
            actual_sha = sha256_file(pack_path)
            if actual_sha != manifest.vocab.sha256:
                errors.append(
                    f"SHA-256 mismatch for {pack_name}: {actual_sha} != {manifest.vocab.sha256}"
                )
            else:
                vbundle = VocabBundle.model_validate(read_gzip_json(pack_path))
                if len(vbundle.cards) != manifest.vocab.cardCount:
                    errors.append(
                        f"Vocab card count mismatch: {len(vbundle.cards)} != {manifest.vocab.cardCount}"
                    )

    return errors
