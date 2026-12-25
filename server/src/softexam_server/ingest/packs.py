"""Idempotent importer for Step 1 ETL static packs (chXX_v*.json.gz, vocab_v*.json.gz, manifest.json)."""

from __future__ import annotations

import gzip
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from softexam_server.config import CHAPTER_REGISTRY
from softexam_server.models import Chapter, PublishRelease, Question, Topic, VocabCard


@dataclass
class PackImportStats:
    chapters_imported: list[int] = field(default_factory=list)
    topics_upserted: int = 0
    questions_inserted: int = 0
    questions_updated: int = 0
    vocab_inserted: int = 0
    vocab_updated: int = 0
    release_version: str | None = None


def _read_gzip_json(path: Path) -> dict[str, Any]:
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return json.load(fh)


def _compact_manifest_from_raw(raw_manifest: dict[str, Any]) -> dict[str, Any]:
    """Normalize Step 1 manifest.json into the lean <3KB runtime manifest payload."""
    chapters_out: list[dict[str, Any]] = []
    for ch in raw_manifest.get("chapters", []):
        bundle_url = str(ch.get("bundleUrl", ""))
        filename = bundle_url.rsplit("/", 1)[-1] if "/" in bundle_url else bundle_url
        chapters_out.append(
            {
                "chapterId": int(ch["chapterId"]),
                "version": int(ch.get("version", 1)),
                "questionCount": int(ch.get("questionCount", 0)),
                "sha256": str(ch["sha256"]),
                "bundleUrl": bundle_url,
                "filename": filename,
            }
        )

    vocab_raw = raw_manifest.get("vocab")
    vocab_out: dict[str, Any] | None = None
    if isinstance(vocab_raw, dict):
        v_url = str(vocab_raw.get("bundleUrl", ""))
        v_file = v_url.rsplit("/", 1)[-1] if "/" in v_url else v_url
        vocab_out = {
            "version": int(vocab_raw.get("version", 1)),
            "cardCount": int(vocab_raw.get("cardCount", 0)),
            "sha256": str(vocab_raw["sha256"]),
            "bundleUrl": v_url,
            "filename": v_file,
        }

    return {
        "globalVersion": str(raw_manifest.get("globalVersion", "2026.05.1")),
        "minClientVersion": str(raw_manifest.get("minClientVersion", "1.0.0")),
        "releaseNotes": str(raw_manifest.get("releaseNotes", "")),
        "chapters": chapters_out,
        "vocab": vocab_out,
    }


def _import_chapter_pack(session: Session, pack_path: Path, stats: PackImportStats) -> None:
    payload = _read_gzip_json(pack_path)
    chapter_id = int(payload["chapter_id"])
    meta = CHAPTER_REGISTRY[chapter_id]

    chapter = session.get(Chapter, chapter_id)
    mindmap_urls = payload.get("mindmap_urls") or []
    first_mindmap = str(mindmap_urls[0]) if mindmap_urls else None
    if chapter is None:
        chapter = Chapter(
            id=chapter_id,
            stage_no=meta.stage_no,
            stage_name=meta.stage_name,
            name=meta.name,
            score_label=meta.score_label,
            mindmap_url=first_mindmap,
            pack_version=int(payload.get("version", 1)),
        )
        session.add(chapter)
    else:
        chapter.pack_version = int(payload.get("version", chapter.pack_version))
        if first_mindmap:
            chapter.mindmap_url = first_mindmap
    session.flush()

    # Upsert topics by (chapter_id, name)
    topic_map: dict[str, Topic] = {}
    existing_topics = session.scalars(
        select(Topic).where(Topic.chapter_id == chapter_id)
    ).all()
    for t in existing_topics:
        topic_map[t.name] = t

    for idx, t_data in enumerate(payload.get("topics", [])):
        t_name = str(t_data["name"]).strip()
        if not t_name:
            continue
        topic = topic_map.get(t_name)
        if topic is None:
            topic = Topic(
                chapter_id=chapter_id,
                name=t_name,
                importance=str(t_data.get("importance", "必背")),
                sort_order=int(t_data.get("sort_order", idx)),
            )
            session.add(topic)
            session.flush()
            topic_map[t_name] = topic
        else:
            topic.importance = str(t_data.get("importance", topic.importance))
            topic.sort_order = int(t_data.get("sort_order", idx))
        stats.topics_upserted += 1

    # Upsert questions by immutable question_uid (Guardrail #4)
    for q_data in payload.get("questions", []):
        uid = str(q_data["uid"])
        t_name = str(q_data.get("topic_name", "")).strip()
        topic_obj = topic_map.get(t_name)
        if t_name and topic_obj is None:
            topic_obj = Topic(
                chapter_id=chapter_id,
                name=t_name,
                importance=str(q_data.get("importance", "必背")),
                sort_order=len(topic_map),
            )
            session.add(topic_obj)
            session.flush()
            topic_map[t_name] = topic_obj
            stats.topics_upserted += 1

        existing = session.get(Question, uid)
        if existing is None:
            # Handle stem_hash collision gracefully if same content arrived with another uid
            by_hash = session.scalar(
                select(Question).where(Question.stem_hash == str(q_data["stem_hash"]))
            )
            if by_hash is not None:
                existing = by_hash

        if existing is None:
            session.add(
                Question(
                    uid=uid,
                    chapter_id=chapter_id,
                    topic_id=topic_obj.id if topic_obj else None,
                    topic_name=t_name,
                    importance=str(q_data.get("importance", "必背")),
                    source_name=str(q_data.get("source_name", "语雀核心库")),
                    exam_session=q_data.get("exam_session"),
                    exam_no=q_data.get("exam_no"),
                    is_multi_blank=bool(q_data.get("is_multi_blank", False)),
                    grid2x2=bool(q_data.get("grid2x2", False)),
                    shared_stem=str(q_data["shared_stem"]),
                    code_block=q_data.get("code_block"),
                    diagram_urls=list(q_data.get("diagram_urls") or []),
                    sub_questions=list(q_data.get("sub_questions") or []),
                    quality_flags=list(q_data.get("quality_flags") or []),
                    source_pages=list(q_data.get("source_pages") or []),
                    analysis_image_urls=list(q_data.get("analysis_image_urls") or []),
                    merged_sessions=list(q_data.get("merged_sessions") or []),
                    stem_hash=str(q_data["stem_hash"]),
                    status=str(q_data.get("status", "published")),
                    version=int(payload.get("version", 1)),
                )
            )
            stats.questions_inserted += 1
        else:
            existing.chapter_id = chapter_id
            existing.topic_id = topic_obj.id if topic_obj else existing.topic_id
            existing.topic_name = t_name
            existing.importance = str(q_data.get("importance", existing.importance))
            existing.source_name = str(q_data.get("source_name", existing.source_name))
            existing.exam_session = q_data.get("exam_session")
            existing.exam_no = q_data.get("exam_no")
            existing.is_multi_blank = bool(q_data.get("is_multi_blank", False))
            existing.grid2x2 = bool(q_data.get("grid2x2", False))
            existing.shared_stem = str(q_data["shared_stem"])
            existing.code_block = q_data.get("code_block")
            existing.diagram_urls = list(q_data.get("diagram_urls") or [])
            existing.sub_questions = list(q_data.get("sub_questions") or [])
            existing.quality_flags = list(q_data.get("quality_flags") or [])
            existing.source_pages = list(q_data.get("source_pages") or [])
            existing.analysis_image_urls = list(q_data.get("analysis_image_urls") or [])
            existing.merged_sessions = list(q_data.get("merged_sessions") or [])
            existing.status = str(q_data.get("status", existing.status))
            existing.version = int(payload.get("version", existing.version))
            stats.questions_updated += 1

    stats.chapters_imported.append(chapter_id)


def _import_vocab_pack(session: Session, pack_path: Path, stats: PackImportStats) -> None:
    payload = _read_gzip_json(pack_path)
    version = int(payload.get("version", 1))
    ch15 = session.get(Chapter, 15)
    if ch15 is not None:
        ch15.pack_version = version

    for card_data in payload.get("cards", []):
        uid = str(card_data["uid"])
        existing = session.get(VocabCard, uid)
        if existing is None:
            session.add(
                VocabCard(
                    uid=uid,
                    chapter_id=15,
                    en=str(card_data["en"]),
                    zh=str(card_data["zh"]),
                    category=str(card_data.get("category", "核心高频词")),
                    source_page=int(card_data.get("source_page", 1)),
                    version=version,
                )
            )
            stats.vocab_inserted += 1
        else:
            existing.en = str(card_data["en"])
            existing.zh = str(card_data["zh"])
            existing.category = str(card_data.get("category", existing.category))
            existing.source_page = int(card_data.get("source_page", existing.source_page))
            existing.version = version
            stats.vocab_updated += 1


def import_packs_directory(
    session: Session,
    packs_dir: Path,
    *,
    channel: str = "production",
) -> PackImportStats:
    """Idempotently import all chapter packs, vocab pack, and manifest.json into DB."""
    if not packs_dir.is_dir():
        raise FileNotFoundError(f"PACKS_DIR does not exist: {packs_dir}")

    stats = PackImportStats()

    # Import all chapter packs in deterministic chapter order
    for ch_pack in sorted(packs_dir.glob("ch*_v*.json.gz")):
        _import_chapter_pack(session, ch_pack, stats)

    # Import vocab pack(s)
    for vocab_pack in sorted(packs_dir.glob("vocab_v*.json.gz")):
        _import_vocab_pack(session, vocab_pack, stats)

    # Sync manifest.json into publish_releases
    manifest_path = packs_dir / "manifest.json"
    if manifest_path.is_file():
        raw_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        compact_manifest = _compact_manifest_from_raw(raw_manifest)
        global_version = compact_manifest["globalVersion"]

        existing_active = session.scalars(
            select(PublishRelease).where(
                PublishRelease.channel == channel,
                PublishRelease.is_active.is_(True),
            )
        ).all()
        matched_same: PublishRelease | None = None
        for rel in existing_active:
            if rel.global_version == global_version:
                matched_same = rel
            else:
                rel.is_active = False

        if matched_same is not None:
            matched_same.min_client_version = compact_manifest["minClientVersion"]
            matched_same.release_notes = compact_manifest["releaseNotes"]
            matched_same.manifest_payload = compact_manifest
        else:
            session.add(
                PublishRelease(
                    channel=channel,
                    global_version=global_version,
                    min_client_version=compact_manifest["minClientVersion"],
                    release_notes=compact_manifest["releaseNotes"],
                    manifest_payload=compact_manifest,
                    is_active=True,
                )
            )
        stats.release_version = global_version

    session.commit()
    return stats
