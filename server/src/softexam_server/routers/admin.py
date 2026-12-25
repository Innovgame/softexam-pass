"""Developer Admin API: split-screen PDF proofing, deduped import, canary/prod/rollback publish & feedback resolution."""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import re
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal
from urllib.parse import quote

import pymupdf
from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse, Response
from PIL import Image
from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session

from softexam_server.admin_ui import ADMIN_CONSOLE_HTML
from softexam_server.config import CHAPTER_REGISTRY, ServerSettings
from softexam_server.deps import get_app_settings, get_db, require_admin
from softexam_server.models import (
    Chapter,
    FeedbackReport,
    PublishRelease,
    Question,
    RagExplainCache,
    Topic,
    UserNotification,
    VocabCard,
)
from softexam_server.rag.embeddings import EmbeddingProvider, cosine_similarity
from softexam_server.routers.sync import _build_manifest_response
from softexam_server.schemas import (
    AdminFeedbackItemDTO,
    AdminFeedbackListResponse,
    AdminFeedbackResolveRequest,
    AdminFeedbackResolveResponse,
    AdminImportDuplicateHit,
    AdminImportResponse,
    AdminPublishRequest,
    AdminPublishResponse,
    AdminQuestionDTO,
    AdminQuestionListResponse,
    AdminQuestionPatchRequest,
    AdminReleaseItemDTO,
    AdminReleasesResponse,
)

ui_router = APIRouter(tags=["admin-ui"])
router = APIRouter(
    prefix="/api/v1/admin",
    tags=["admin"],
    dependencies=[Depends(require_admin)],
)

MAX_RETAINED_PROD_SNAPSHOTS = 5
VECTOR_DUP_THRESHOLD = 0.93

_CHAPTER_DIR_PREFIXES: dict[int, str] = {
    1: "1计算机系统",
    2: "2程序设计语言",
    3: "3知识产权",
    4: "4数据库",
    5: "5面向对象",
    6: "6UML",
    7: "7设计模式",
    8: "8操作系统",
    9: "9结构化开发",
    10: "10软件工程",
    11: "11信息安全",
    12: "12计算机网络",
    13: "13数据结构",
    14: "14算法",
    15: "15计算机专业英语",
}

_EXAM_PREFIX_RE = re.compile(
    r"^(?:(?:20\d{2})\s*年?\s*(?:上半年|下半年|上|下|5月|11月)\s*)?(?:第?\s*\d+\s*题[、.．:：]?\s*|\d+\s*[、.．]\s*)?"
)
_PUNCT_SPACE_RE = re.compile(r"[\s\u3000，。！？、；：（）()【】\[\]《》“”‘’\"'.,!?;:\-_—·]+")
_BLANK_NUM_RE = re.compile(r"[（(]\s*\d{1,3}\s*[）)]")
_SAFE_VERSION_RE = re.compile(r"[^a-zA-Z0-9._-]+")


def _normalize_stem(stem: str) -> str:
    cleaned = _EXAM_PREFIX_RE.sub("", stem.strip())
    cleaned = _BLANK_NUM_RE.sub("()", cleaned)
    cleaned = _PUNCT_SPACE_RE.sub("", cleaned).lower()
    return cleaned


def _compute_stem_hash(stem: str) -> str:
    norm = _normalize_stem(stem)
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()


def _safe_version_dirname(version: str) -> str:
    safe = _SAFE_VERSION_RE.sub("_", version.strip())
    return safe or "release"


def _question_to_dto(q: Question) -> AdminQuestionDTO:
    ch_meta = CHAPTER_REGISTRY.get(q.chapter_id)
    return AdminQuestionDTO(
        uid=q.uid,
        chapter_id=q.chapter_id,
        chapter_name=ch_meta.name if ch_meta else f"第{q.chapter_id}章",
        topic_name=q.topic_name,
        importance=q.importance,
        source_name=q.source_name,
        exam_session=q.exam_session,
        exam_no=q.exam_no,
        is_multi_blank=q.is_multi_blank,
        grid2x2=q.grid2x2,
        shared_stem=q.shared_stem,
        code_block=q.code_block,
        diagram_urls=list(q.diagram_urls or []),
        analysis_image_urls=list(q.analysis_image_urls or []),
        source_pages=list(q.source_pages or []),
        sub_questions=list(q.sub_questions or []),
        quality_flags=list(q.quality_flags or []),
        status=q.status,
        version=q.version,
        updated_at=q.updated_at,
    )


def _resolve_chapter_pdf(
    raw_data_dir: Path, chapter_id: int, source: Literal["questions", "analysis"]
) -> Path | None:
    """Locate a read-only Yuque PDF for a given chapter (never modifies raw_data_dir)."""
    prefix = _CHAPTER_DIR_PREFIXES.get(chapter_id)
    if not prefix or not raw_data_dir.is_dir():
        return None
    chapter_dir: Path | None = None
    for entry in sorted(raw_data_dir.iterdir()):
        if entry.is_dir() and entry.name.startswith(prefix):
            chapter_dir = entry
            break
    if chapter_dir is None:
        return None

    for pdf in sorted(chapter_dir.glob("*.pdf")):
        stem = pdf.stem
        if source == "analysis" and "真题解析" in stem:
            return pdf
        if source == "questions" and "真题" in stem and "真题解析" not in stem:
            return pdf
    return None


def _resolve_fallback_asset(question: Question, settings: ServerSettings) -> Path | None:
    candidates = list(question.diagram_urls or []) + list(question.analysis_image_urls or [])
    processed_root = settings.packs_dir.parent.resolve()
    for rel in candidates:
        cleaned = str(rel).lstrip("/")
        if not cleaned:
            continue
        p = (processed_root / cleaned).resolve()
        if processed_root in p.parents and p.is_file():
            return p
    return None


def _deterministic_gzip(obj: dict[str, Any]) -> tuple[bytes, str]:
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    compressed = gzip.compress(raw, compresslevel=9, mtime=0)
    return compressed, hashlib.sha256(compressed).hexdigest()


def _list_disk_snapshots(releases_dir: Path) -> list[str]:
    if not releases_dir.is_dir():
        return []
    return sorted(
        [d.name for d in releases_dir.iterdir() if d.is_dir() and (d / "manifest.json").is_file()],
        reverse=True,
    )


def _prune_old_prod_snapshots(db: Session, settings: ServerSettings) -> list[str]:
    """Keep the latest 5 production snapshots + active canary/production snapshots on disk."""
    releases_dir = settings.releases_dir
    if not releases_dir.is_dir():
        return []

    prod_releases = db.scalars(
        select(PublishRelease)
        .where(PublishRelease.channel == "production")
        .order_by(desc(PublishRelease.created_at), desc(PublishRelease.id))
    ).all()

    keep_names: set[str] = set()
    seen_prod_versions: list[str] = []
    for rel in prod_releases:
        if rel.is_active:
            keep_names.add(_safe_version_dirname(rel.global_version))
        if rel.global_version not in seen_prod_versions:
            seen_prod_versions.append(rel.global_version)
            if len(seen_prod_versions) <= MAX_RETAINED_PROD_SNAPSHOTS:
                keep_names.add(_safe_version_dirname(rel.global_version))

    # Also keep active canary snapshot so canary testers aren't broken
    active_canary = db.scalar(
        select(PublishRelease)
        .where(PublishRelease.channel == "canary", PublishRelease.is_active.is_(True))
        .order_by(desc(PublishRelease.created_at), desc(PublishRelease.id))
        .limit(1)
    )
    if active_canary is not None:
        keep_names.add(_safe_version_dirname(active_canary.global_version))

    for child in list(releases_dir.iterdir()):
        if child.is_dir() and child.name not in keep_names:
            shutil.rmtree(child, ignore_errors=True)

    return _list_disk_snapshots(releases_dir)


def _next_auto_version(db: Session, mode: Literal["canary", "production"]) -> str:
    now = datetime.now(timezone.utc)
    prefix = f"{now.year}.{now.month:02d}."
    existing_versions = db.scalars(select(PublishRelease.global_version)).all()
    max_seq = 0
    for ver in existing_versions:
        m = re.match(r"^\d{4}\.\d{2}\.(\d+)", ver)
        if m:
            max_seq = max(max_seq, int(m.group(1)))
    seq = max_seq + 1
    suffix = "-canary" if mode == "canary" else ""
    return f"{prefix}{seq}{suffix}"


# ==============================================================================
# Single-Page Split-Screen Proofing & Release Console (GET /admin)
# ==============================================================================


@ui_router.get("/admin", response_class=HTMLResponse)
def admin_console_page() -> HTMLResponse:
    """Serve zero-build developer split-screen PDF proofing & release console."""
    return HTMLResponse(content=ADMIN_CONSOLE_HTML)


# ==============================================================================
# Questions Proofing Endpoints
# ==============================================================================


@router.get("/questions", response_model=AdminQuestionListResponse)
def list_admin_questions(
    status_filter: Literal["draft", "published", "archived"] | None = Query(
        default=None, alias="status"
    ),
    chapter_id: int | None = Query(default=None, ge=1, le=15),
    q: str | None = Query(default=None, max_length=120),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> AdminQuestionListResponse:
    stmt = select(Question)
    if status_filter is not None:
        stmt = stmt.where(Question.status == status_filter)
    if chapter_id is not None:
        stmt = stmt.where(Question.chapter_id == chapter_id)
    if q and q.strip():
        kw = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Question.uid.ilike(kw),
                Question.shared_stem.ilike(kw),
                Question.topic_name.ilike(kw),
                Question.exam_session.ilike(kw),
            )
        )

    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = db.scalars(
        stmt.order_by(Question.chapter_id.asc(), Question.uid.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    counts_raw = db.execute(
        select(Question.status, func.count(Question.uid)).group_by(Question.status)
    ).all()
    status_counts = {str(st): int(cnt) for st, cnt in counts_raw}

    return AdminQuestionListResponse(
        total=total,
        page=page,
        page_size=page_size,
        status_counts=status_counts,
        items=[_question_to_dto(r) for r in rows],
    )


@router.get("/questions/{uid}/source-preview", response_model=None)
def get_question_source_preview(
    uid: str,
    page: int | None = Query(default=None, ge=1),
    source: Literal["questions", "analysis"] = Query(default="questions"),
    fmt: Literal["png", "webp"] = Query(default="png", alias="format"),
    dpi: int = Query(default=150, ge=72, le=240),
    db: Session = Depends(get_db),
    settings: ServerSettings = Depends(get_app_settings),
) -> Response:
    question = db.get(Question, uid)
    if question is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Question not found: {uid}")

    pdf_path = _resolve_chapter_pdf(settings.raw_data_dir, question.chapter_id, source)
    target_page = page or (int(question.source_pages[0]) if question.source_pages else 1)

    if pdf_path is not None and pdf_path.is_file():
        doc = pymupdf.open(str(pdf_path))
        try:
            total_pages = len(doc)
            clamped_page = max(1, min(target_page, total_pages))
            zoom = dpi / 72.0
            pix = doc[clamped_page - 1].get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
            if fmt == "webp":
                img = Image.open(io.BytesIO(pix.tobytes("png")))
                buf = io.BytesIO()
                img.save(buf, format="WEBP", quality=85)
                img_bytes = buf.getvalue()
                media_type = "image/webp"
            else:
                img_bytes = pix.tobytes("png")
                media_type = "image/png"
        finally:
            doc.close()

        return Response(
            content=img_bytes,
            media_type=media_type,
            headers={
                "X-Preview-Source": "pdf",
                "X-Preview-Page": str(clamped_page),
                "X-Preview-Total-Pages": str(total_pages),
                "X-Preview-Pdf": quote(pdf_path.name),
                "Cache-Control": "private, max-age=120",
            },
        )

    # Graceful fallback to extracted local diagram / analysis image if available
    asset_path = _resolve_fallback_asset(question, settings)
    if asset_path is not None:
        ext = asset_path.suffix.lower()
        media_type = "image/webp" if ext == ".webp" else "image/png"
        return Response(
            content=asset_path.read_bytes(),
            media_type=media_type,
            headers={
                "X-Preview-Source": "asset",
                "X-Preview-Asset": quote(asset_path.name),
                "Cache-Control": "private, max-age=120",
            },
        )

    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=(
            f"源 PDF 未找到（chapter_id={question.chapter_id}, source={source}），且该题无已抽取配图。"
            "请确认 RAW_DATA_DIR 已指向本地只读资料目录。"
        ),
    )


@router.patch("/questions/{uid}", response_model=AdminQuestionDTO)
def patch_admin_question(
    uid: str,
    req: AdminQuestionPatchRequest,
    db: Session = Depends(get_db),
) -> AdminQuestionDTO:
    question = db.get(Question, uid)
    if question is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Question not found: {uid}")

    content_changed = False
    if req.shared_stem is not None:
        new_stem = req.shared_stem.strip()
        if not new_stem:
            raise HTTPException(status_code=400, detail="shared_stem cannot be empty")
        new_hash = _compute_stem_hash(new_stem)
        collision = db.scalar(
            select(Question).where(Question.stem_hash == new_hash, Question.uid != uid)
        )
        if collision is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Normalized stem collides with existing question {collision.uid}",
            )
        question.shared_stem = new_stem
        question.stem_hash = new_hash
        content_changed = True

    if req.code_block is not None:
        question.code_block = req.code_block
        content_changed = True

    if req.topic_name is not None:
        t_name = req.topic_name.strip()
        question.topic_name = t_name
        if t_name:
            topic = db.scalar(
                select(Topic).where(Topic.chapter_id == question.chapter_id, Topic.name == t_name)
            )
            if topic is None:
                topic = Topic(
                    chapter_id=question.chapter_id,
                    name=t_name,
                    importance=req.importance or question.importance,
                )
                db.add(topic)
                db.flush()
            question.topic_id = topic.id

    if req.importance is not None:
        question.importance = req.importance
    if req.exam_session is not None:
        question.exam_session = req.exam_session
    if req.exam_no is not None:
        question.exam_no = req.exam_no
    if req.is_multi_blank is not None:
        question.is_multi_blank = req.is_multi_blank
    if req.grid2x2 is not None:
        question.grid2x2 = req.grid2x2
    if req.sub_questions is not None:
        if len(req.sub_questions) == 0:
            raise HTTPException(status_code=400, detail="sub_questions must not be empty")
        question.sub_questions = req.sub_questions
        question.is_multi_blank = len(req.sub_questions) > 1
        content_changed = True
    if req.quality_flags is not None:
        question.quality_flags = req.quality_flags
    if req.status is not None:
        question.status = req.status
        if req.status == "published" and req.quality_flags is None:
            # Clear suspected_duplicate/missing flags once human explicitly approves
            question.quality_flags = [
                f for f in (question.quality_flags or []) if not f.startswith("suspected_duplicate")
            ]

    question.version = int(question.version or 1) + 1
    question.updated_at = datetime.now(timezone.utc)

    # Invalidate cached RAG explanations when content changes so textbook citations stay fresh
    if content_changed:
        cached_rows = db.scalars(
            select(RagExplainCache).where(RagExplainCache.question_uid == uid)
        ).all()
        for row in cached_rows:
            db.delete(row)
        question.ai_explain_cache = None

    db.commit()
    db.refresh(question)
    return _question_to_dto(question)


# ==============================================================================
# Bulk Question Import with Exact stem_hash + Vector (>0.93) Dedup
# ==============================================================================


@router.post("/import", response_model=AdminImportResponse)
def admin_import_questions(
    payload: dict[str, Any] | list[dict[str, Any]] = Body(...),
    request: Request = None,  # type: ignore[assignment]
    db: Session = Depends(get_db),
) -> AdminImportResponse:
    """Import canonical JSON, ETL chapter bundle, or external question array with 2-stage dedup."""
    default_chapter_id: int | None = None
    default_source = "外部导入题库"
    raw_items: list[dict[str, Any]]

    if isinstance(payload, list):
        raw_items = [x for x in payload if isinstance(x, dict)]
    elif isinstance(payload, dict):
        if "chapter_id" in payload and payload["chapter_id"] is not None:
            default_chapter_id = int(payload["chapter_id"])
        if payload.get("source_name"):
            default_source = str(payload["source_name"])
        if isinstance(payload.get("questions"), list):
            raw_items = [x for x in payload["questions"] if isinstance(x, dict)]
        else:
            raise HTTPException(
                status_code=400,
                detail="JSON object payload must contain a 'questions' list (or submit a JSON array)",
            )
    else:
        raise HTTPException(status_code=400, detail="Unsupported import payload")

    embedder: EmbeddingProvider = request.app.state.embedder

    # Pre-load existing hashes (both stored stem_hash and live normalized stem hash)
    existing_by_hash: dict[str, Question] = {}
    for q in db.scalars(select(Question)).all():
        existing_by_hash[q.stem_hash] = q
        existing_by_hash[_compute_stem_hash(q.shared_stem)] = q
    chapter_vec_cache: dict[int, list[tuple[str, list[float]]]] = {}

    def _get_chapter_vecs(cid: int) -> list[tuple[str, list[float]]]:
        if cid not in chapter_vec_cache:
            qs = db.scalars(
                select(Question).where(Question.chapter_id == cid, Question.status != "archived")
            ).all()
            stems = [_normalize_stem(q.shared_stem) or q.shared_stem for q in qs]
            vecs = embedder.embed_texts(stems) if stems else []
            chapter_vec_cache[cid] = [(q.uid, v) for q, v in zip(qs, vecs)]
        return chapter_vec_cache[cid]

    imported_uids: list[str] = []
    exact_duplicates: list[AdminImportDuplicateHit] = []
    suspected_duplicates: list[AdminImportDuplicateHit] = []
    published_count = 0
    draft_count = 0

    for idx, item in enumerate(raw_items):
        cid = int(item.get("chapter_id") or default_chapter_id or 0)
        if cid not in CHAPTER_REGISTRY or cid == 15:
            raise HTTPException(
                status_code=400,
                detail=f"Item #{idx}: invalid or missing chapter_id (expected 1..14)",
            )
        stem = str(item.get("shared_stem") or item.get("stem") or "").strip()
        if not stem:
            raise HTTPException(status_code=400, detail=f"Item #{idx}: missing shared_stem")

        sub_qs = item.get("sub_questions")
        if not isinstance(sub_qs, list) or not sub_qs:
            # Allow flat external single-choice format: {options: [...], answer: "A", analysis: "..."}
            opts = item.get("options") or []
            sub_qs = [
                {
                    "label": str(item.get("exam_no") or "1"),
                    "options": [str(o) for o in opts],
                    "option_images": [],
                    "answer": str(item.get("answer") or ""),
                    "analysis": str(item.get("analysis") or ""),
                }
            ]

        stem_hash = _compute_stem_hash(stem)
        # Stage 1: Exact normalized stem_hash deduplication
        if stem_hash in existing_by_hash:
            matched = existing_by_hash[stem_hash]
            exact_duplicates.append(
                AdminImportDuplicateHit(
                    incoming_index=idx,
                    matched_uid=matched.uid,
                    reason="exact_stem_hash",
                    similarity=1.0,
                    stem_excerpt=stem[:100],
                )
            )
            continue

        # Stage 2: Vector cosine similarity > 0.93 suspected duplicate detection
        norm_stem = _normalize_stem(stem) or stem
        incoming_vec = embedder.embed_query(norm_stem)
        best_sim = 0.0
        best_uid = ""
        for existing_uid, existing_vec in _get_chapter_vecs(cid):
            sim = cosine_similarity(incoming_vec, existing_vec)
            if sim > best_sim:
                best_sim = sim
                best_uid = existing_uid

        quality_flags = list(item.get("quality_flags") or [])
        target_status = str(item.get("status") or "published")
        if target_status not in ("draft", "published", "archived"):
            target_status = "draft"

        if best_sim > VECTOR_DUP_THRESHOLD and best_uid:
            target_status = "draft"
            flag = f"suspected_duplicate:{best_uid}:{best_sim:.3f}"
            if flag not in quality_flags:
                quality_flags.append(flag)
            suspected_duplicates.append(
                AdminImportDuplicateHit(
                    incoming_index=idx,
                    matched_uid=best_uid,
                    reason="vector_similarity",
                    similarity=round(best_sim, 4),
                    stem_excerpt=stem[:100],
                )
            )

        # Basic completeness audit -> incomplete items fall into draft
        for sq in sub_qs:
            if not str(sq.get("answer") or "").strip():
                target_status = "draft"
                if "missing_answer" not in quality_flags:
                    quality_flags.append("missing_answer")
            if len(sq.get("options") or []) < 4:
                target_status = "draft"
                if "invalid_option_count" not in quality_flags:
                    quality_flags.append("invalid_option_count")

        uid = str(item.get("uid") or "").strip() or f"q_ch{cid:02d}_imp_{stem_hash[:12]}"
        if db.get(Question, uid) is not None:
            uid = f"q_ch{cid:02d}_imp_{stem_hash[:10]}_{idx}"

        t_name = str(item.get("topic_name") or CHAPTER_REGISTRY[cid].name).strip()
        topic = db.scalar(select(Topic).where(Topic.chapter_id == cid, Topic.name == t_name))
        if topic is None:
            topic = Topic(
                chapter_id=cid,
                name=t_name,
                importance=str(item.get("importance") or "必背"),
            )
            db.add(topic)
            db.flush()

        q_obj = Question(
            uid=uid,
            chapter_id=cid,
            topic_id=topic.id,
            topic_name=t_name,
            importance=str(item.get("importance") or "必背"),
            source_name=str(item.get("source_name") or default_source),
            exam_session=item.get("exam_session"),
            exam_no=item.get("exam_no"),
            is_multi_blank=bool(item.get("is_multi_blank", len(sub_qs) > 1)),
            grid2x2=bool(item.get("grid2x2", False)),
            shared_stem=stem,
            code_block=item.get("code_block"),
            diagram_urls=list(item.get("diagram_urls") or []),
            sub_questions=sub_qs,
            quality_flags=quality_flags,
            source_pages=list(item.get("source_pages") or []),
            analysis_image_urls=list(item.get("analysis_image_urls") or []),
            merged_sessions=list(item.get("merged_sessions") or []),
            stem_hash=stem_hash,
            status=target_status,
            version=1,
        )
        db.add(q_obj)
        existing_by_hash[stem_hash] = q_obj
        _get_chapter_vecs(cid).append((uid, incoming_vec))
        imported_uids.append(uid)
        if target_status == "published":
            published_count += 1
        elif target_status == "draft":
            draft_count += 1

    db.commit()

    return AdminImportResponse(
        received_count=len(raw_items),
        imported_count=len(imported_uids),
        published_count=published_count,
        draft_count=draft_count,
        exact_duplicate_count=len(exact_duplicates),
        suspected_duplicate_count=len(suspected_duplicates),
        imported_uids=imported_uids,
        exact_duplicates=exact_duplicates,
        suspected_duplicates=suspected_duplicates,
    )


# ==============================================================================
# Publish (Canary / Production) & 3-Second Atomic Rollback
# ==============================================================================


def _build_and_snapshot_release(
    db: Session,
    settings: ServerSettings,
    *,
    channel: Literal["canary", "production"],
    global_version: str,
    release_notes: str,
    min_client_version: str,
) -> tuple[dict[str, Any], int, list[str]]:
    """Build deterministic .json.gz packs from published DB rows, archive to releases/<ver>/."""
    settings.packs_dir.mkdir(parents=True, exist_ok=True)
    snap_dir = settings.releases_dir / _safe_version_dirname(global_version)
    snap_dir.mkdir(parents=True, exist_ok=True)

    # Read currently active release on this channel to detect unchanged chapters for delta versioning
    prev_rel = db.scalar(
        select(PublishRelease)
        .where(PublishRelease.channel == channel, PublishRelease.is_active.is_(True))
        .order_by(desc(PublishRelease.created_at), desc(PublishRelease.id))
        .limit(1)
    )
    prev_ch_map: dict[int, dict[str, Any]] = {}
    if prev_rel and isinstance(prev_rel.manifest_payload, dict):
        for entry in prev_rel.manifest_payload.get("chapters", []):
            prev_ch_map[int(entry["chapterId"])] = entry

    chapters_manifest: list[dict[str, Any]] = []
    total_published = 0

    for cid in range(1, 15):
        meta = CHAPTER_REGISTRY[cid]
        chapter_row = db.get(Chapter, cid)
        pub_qs = db.scalars(
            select(Question)
            .where(Question.chapter_id == cid, Question.status == "published")
            .order_by(Question.uid.asc())
        ).all()
        if not pub_qs:
            continue

        total_published += len(pub_qs)
        topics_rows = db.scalars(
            select(Topic).where(Topic.chapter_id == cid).order_by(Topic.sort_order.asc(), Topic.id.asc())
        ).all()
        topic_counts: dict[str, int] = {}
        for q in pub_qs:
            topic_counts[q.topic_name] = topic_counts.get(q.topic_name, 0) + 1

        topics_payload = [
            {
                "name": t.name,
                "importance": t.importance,
                "question_count": topic_counts.get(t.name, 0),
                "sort_order": t.sort_order,
            }
            for t in topics_rows
            if topic_counts.get(t.name, 0) > 0
        ]

        # Build canonical chapter pack payload (version placeholder updated once hash diff checked)
        base_questions_payload = [
            {
                "uid": q.uid,
                "chapter_id": q.chapter_id,
                "topic_name": q.topic_name,
                "importance": q.importance,
                "source_name": q.source_name,
                "exam_session": q.exam_session,
                "exam_no": q.exam_no,
                "is_multi_blank": q.is_multi_blank,
                "grid2x2": q.grid2x2,
                "shared_stem": q.shared_stem,
                "code_block": q.code_block,
                "diagram_urls": list(q.diagram_urls or []),
                "sub_questions": list(q.sub_questions or []),
                "stem_hash": q.stem_hash,
                "status": q.status,
                "quality_flags": list(q.quality_flags or []),
                "source_pages": list(q.source_pages or []),
                "analysis_image_urls": list(q.analysis_image_urls or []),
                "merged_sessions": list(q.merged_sessions or []),
            }
            for q in pub_qs
        ]

        prev_entry = prev_ch_map.get(cid)
        prev_ver = int(prev_entry["version"]) if prev_entry else int(chapter_row.pack_version if chapter_row else 1)

        # Compute content hash with prev_ver to see if this chapter is unchanged
        candidate_bundle = {
            "chapter_id": cid,
            "stage_no": meta.stage_no,
            "name": meta.name,
            "score_label": meta.score_label,
            "version": prev_ver,
            "mindmap_urls": [chapter_row.mindmap_url] if (chapter_row and chapter_row.mindmap_url) else [],
            "topics": topics_payload,
            "questions": base_questions_payload,
        }
        gz_bytes, sha = _deterministic_gzip(candidate_bundle)

        if prev_entry is not None and prev_entry.get("sha256") == sha:
            ch_ver = prev_ver
        else:
            ch_ver = max(prev_ver, int(chapter_row.pack_version if chapter_row else 0)) + (
                1 if prev_entry is not None else 0
            )
            if ch_ver < 1:
                ch_ver = 1
            if ch_ver != prev_ver:
                candidate_bundle["version"] = ch_ver
                gz_bytes, sha = _deterministic_gzip(candidate_bundle)

        if chapter_row is not None and ch_ver > chapter_row.pack_version:
            chapter_row.pack_version = ch_ver

        pack_name = f"ch{cid:02d}_v{ch_ver}.json.gz"
        (snap_dir / pack_name).write_bytes(gz_bytes)
        (settings.packs_dir / pack_name).write_bytes(gz_bytes)

        bundle_url = (
            f"{settings.pack_public_base_url}/{pack_name}"
            if settings.pack_public_base_url
            else f"/api/v1/sync/packs/{pack_name}"
        )
        chapters_manifest.append(
            {
                "chapterId": cid,
                "version": ch_ver,
                "questionCount": len(pub_qs),
                "sha256": sha,
                "bundleUrl": bundle_url,
                "filename": pack_name,
            }
        )

    # Chapter 15 Vocab pack
    vocab_cards = db.scalars(select(VocabCard).order_by(VocabCard.uid.asc())).all()
    vocab_manifest: dict[str, Any] | None = None
    if vocab_cards:
        ch15 = db.get(Chapter, 15)
        prev_v = prev_rel.manifest_payload.get("vocab") if (prev_rel and isinstance(prev_rel.manifest_payload, dict)) else None
        v_ver = int(prev_v["version"]) if isinstance(prev_v, dict) else int(ch15.pack_version if ch15 else 1)
        vocab_bundle = {
            "chapter_id": 15,
            "name": CHAPTER_REGISTRY[15].name,
            "score_label": CHAPTER_REGISTRY[15].score_label,
            "version": v_ver,
            "cards": [
                {
                    "uid": c.uid,
                    "en": c.en,
                    "zh": c.zh,
                    "category": c.category,
                    "source_page": c.source_page,
                }
                for c in vocab_cards
            ],
        }
        v_gz, v_sha = _deterministic_gzip(vocab_bundle)
        if isinstance(prev_v, dict) and prev_v.get("sha256") != v_sha:
            v_ver += 1
            vocab_bundle["version"] = v_ver
            v_gz, v_sha = _deterministic_gzip(vocab_bundle)
        if ch15 is not None and v_ver > ch15.pack_version:
            ch15.pack_version = v_ver

        v_name = f"vocab_v{v_ver}.json.gz"
        (snap_dir / v_name).write_bytes(v_gz)
        (settings.packs_dir / v_name).write_bytes(v_gz)
        v_url = (
            f"{settings.pack_public_base_url}/{v_name}"
            if settings.pack_public_base_url
            else f"/api/v1/sync/packs/{v_name}"
        )
        vocab_manifest = {
            "version": v_ver,
            "cardCount": len(vocab_cards),
            "sha256": v_sha,
            "bundleUrl": v_url,
            "filename": v_name,
        }

    manifest_payload: dict[str, Any] = {
        "globalVersion": global_version,
        "minClientVersion": min_client_version,
        "releaseNotes": release_notes or f"{channel} release {global_version}",
        "chapters": chapters_manifest,
        "vocab": vocab_manifest,
    }
    (snap_dir / "manifest.json").write_text(
        json.dumps(manifest_payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    if channel == "production":
        (settings.packs_dir / "manifest.json").write_text(
            json.dumps(manifest_payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    return manifest_payload, total_published, _list_disk_snapshots(settings.releases_dir)


@router.post("/publish", response_model=AdminPublishResponse)
def admin_publish_or_rollback(
    req: AdminPublishRequest,
    db: Session = Depends(get_db),
    settings: ServerSettings = Depends(get_app_settings),
) -> AdminPublishResponse:
    t0 = time.perf_counter()

    if req.mode == "rollback":
        target_channel: Literal["production", "canary"] = req.channel
        current_active = db.scalar(
            select(PublishRelease)
            .where(PublishRelease.channel == target_channel, PublishRelease.is_active.is_(True))
            .order_by(desc(PublishRelease.created_at), desc(PublishRelease.id))
            .limit(1)
        )
        previous_version = current_active.global_version if current_active else None

        if req.target_version:
            target_release = db.scalar(
                select(PublishRelease)
                .where(
                    PublishRelease.channel == target_channel,
                    PublishRelease.global_version == req.target_version,
                )
                .order_by(desc(PublishRelease.id))
                .limit(1)
            )
        else:
            stmt = select(PublishRelease).where(PublishRelease.channel == target_channel)
            if current_active is not None:
                stmt = stmt.where(PublishRelease.id != current_active.id)
                stmt = stmt.where(PublishRelease.global_version != current_active.global_version)
            target_release = db.scalar(
                stmt.order_by(desc(PublishRelease.created_at), desc(PublishRelease.id)).limit(1)
            )

        if target_release is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No historical {target_channel} release available for rollback"
                + (f" (target_version={req.target_version})" if req.target_version else ""),
            )

        # Restore snapshot packs into packs_dir if any pack file is absent
        snap_dir = settings.releases_dir / _safe_version_dirname(target_release.global_version)
        if snap_dir.is_dir():
            settings.packs_dir.mkdir(parents=True, exist_ok=True)
            for gz_file in snap_dir.glob("*.json.gz"):
                dest = settings.packs_dir / gz_file.name
                if not dest.is_file():
                    shutil.copy2(gz_file, dest)
            if target_channel == "production" and (snap_dir / "manifest.json").is_file():
                shutil.copy2(snap_dir / "manifest.json", settings.packs_dir / "manifest.json")

        # Atomic pointer switch inside a single DB transaction (zero user progress loss)
        all_channel_rels = db.scalars(
            select(PublishRelease).where(PublishRelease.channel == target_channel)
        ).all()
        for rel in all_channel_rels:
            rel.is_active = rel.id == target_release.id
        db.commit()

        manifest_dto = _build_manifest_response(
            target_release.manifest_payload, target_channel, settings
        )
        manifest_bytes = len(manifest_dto.model_dump_json().encode("utf-8"))
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        total_q = sum(c.questionCount for c in manifest_dto.chapters)

        return AdminPublishResponse(
            mode="rollback",
            channel=target_channel,
            global_version=target_release.global_version,
            previous_version=previous_version,
            chapter_count=len(manifest_dto.chapters),
            total_published_questions=total_q,
            manifest_bytes=manifest_bytes,
            retained_snapshots=_list_disk_snapshots(settings.releases_dir),
            elapsed_ms=elapsed_ms,
            manifest=manifest_dto,
        )

    # Canary or Production publish
    target_channel = "canary" if req.mode == "canary" else "production"
    current_active = db.scalar(
        select(PublishRelease)
        .where(PublishRelease.channel == target_channel, PublishRelease.is_active.is_(True))
        .order_by(desc(PublishRelease.created_at), desc(PublishRelease.id))
        .limit(1)
    )
    previous_version = current_active.global_version if current_active else None
    global_version = (req.target_version or "").strip() or _next_auto_version(db, req.mode)

    manifest_payload, total_published, _ = _build_and_snapshot_release(
        db,
        settings,
        channel=target_channel,
        global_version=global_version,
        release_notes=req.release_notes,
        min_client_version=req.min_client_version,
    )

    # Deactivate previous active releases on this channel and insert the new active release
    for rel in db.scalars(
        select(PublishRelease).where(
            PublishRelease.channel == target_channel, PublishRelease.is_active.is_(True)
        )
    ).all():
        rel.is_active = False

    new_rel = PublishRelease(
        channel=target_channel,
        global_version=global_version,
        min_client_version=req.min_client_version,
        release_notes=manifest_payload["releaseNotes"],
        manifest_payload=manifest_payload,
        is_active=True,
    )
    db.add(new_rel)
    db.commit()

    retained = _prune_old_prod_snapshots(db, settings)
    manifest_dto = _build_manifest_response(manifest_payload, target_channel, settings)
    manifest_bytes = len(manifest_dto.model_dump_json().encode("utf-8"))
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    return AdminPublishResponse(
        mode=req.mode,
        channel=target_channel,
        global_version=global_version,
        previous_version=previous_version,
        chapter_count=len(manifest_dto.chapters),
        total_published_questions=total_published,
        manifest_bytes=manifest_bytes,
        retained_snapshots=retained,
        elapsed_ms=elapsed_ms,
        manifest=manifest_dto,
    )


@router.get("/releases", response_model=AdminReleasesResponse)
def list_admin_releases(
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    settings: ServerSettings = Depends(get_app_settings),
) -> AdminReleasesResponse:
    rows = db.scalars(
        select(PublishRelease)
        .order_by(desc(PublishRelease.created_at), desc(PublishRelease.id))
        .limit(limit)
    ).all()
    disk_snaps = set(_list_disk_snapshots(settings.releases_dir))

    active_prod: str | None = None
    active_canary: str | None = None
    items: list[AdminReleaseItemDTO] = []
    for rel in rows:
        if rel.is_active and rel.channel == "production" and active_prod is None:
            active_prod = rel.global_version
        if rel.is_active and rel.channel == "canary" and active_canary is None:
            active_canary = rel.global_version
        chapters = (rel.manifest_payload or {}).get("chapters", [])
        items.append(
            AdminReleaseItemDTO(
                id=rel.id,
                channel=rel.channel,
                global_version=rel.global_version,
                min_client_version=rel.min_client_version,
                release_notes=rel.release_notes,
                chapter_count=len(chapters),
                is_active=rel.is_active,
                has_disk_snapshot=_safe_version_dirname(rel.global_version) in disk_snaps,
                created_at=rel.created_at,
            )
        )

    return AdminReleasesResponse(
        active_production_version=active_prod,
        active_canary_version=active_canary,
        retained_disk_snapshots=sorted(disk_snaps, reverse=True),
        releases=items,
    )


# ==============================================================================
# Feedback Errata Queue & Thank-You Notification Dispatch
# ==============================================================================


def _feedback_to_dto(fb: FeedbackReport, question: Question | None) -> AdminFeedbackItemDTO:
    return AdminFeedbackItemDTO(
        id=fb.id,
        user_id=fb.user_id,
        question_uid=fb.question_uid,
        chapter_id=question.chapter_id if question else None,
        topic_name=question.topic_name if question else "",
        stem_excerpt=(question.shared_stem[:100] if question else ""),
        report_type=fb.report_type,
        detail=fb.detail,
        suggested_answer=fb.suggested_answer,
        status=fb.status,
        resolution_note=fb.resolution_note,
        created_at=fb.created_at,
        resolved_at=fb.resolved_at,
    )


@router.get("/feedback", response_model=AdminFeedbackListResponse)
def list_admin_feedback(
    status_filter: Literal["pending", "resolved", "dismissed"] | None = Query(
        default=None, alias="status"
    ),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=100),
    db: Session = Depends(get_db),
) -> AdminFeedbackListResponse:
    stmt = select(FeedbackReport)
    if status_filter is not None:
        stmt = stmt.where(FeedbackReport.status == status_filter)

    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    pending_count = int(
        db.scalar(
            select(func.count(FeedbackReport.id)).where(FeedbackReport.status == "pending")
        )
        or 0
    )
    rows = db.scalars(
        stmt.order_by(desc(FeedbackReport.created_at), desc(FeedbackReport.id))
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    q_uids = list({r.question_uid for r in rows})
    q_map = (
        {q.uid: q for q in db.scalars(select(Question).where(Question.uid.in_(q_uids))).all()}
        if q_uids
        else {}
    )
    return AdminFeedbackListResponse(
        total=total,
        pending_count=pending_count,
        items=[_feedback_to_dto(r, q_map.get(r.question_uid)) for r in rows],
    )


@router.post("/feedback/{report_id}/resolve", response_model=AdminFeedbackResolveResponse)
def resolve_admin_feedback(
    report_id: int,
    req: AdminFeedbackResolveRequest,
    db: Session = Depends(get_db),
) -> AdminFeedbackResolveResponse:
    report = db.get(FeedbackReport, report_id)
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Feedback report not found: {report_id}",
        )

    now = datetime.now(timezone.utc)
    report.status = req.status
    report.resolution_note = req.resolution_note.strip() or None
    report.resolved_at = now

    question = db.get(Question, report.question_uid)
    notif_id: int | None = None
    notification_sent = False

    if req.status == "resolved" and req.notify_user and report.user_id is not None:
        q_label = (
            f"第{question.exam_no}题"
            if (question is not None and question.exam_no is not None)
            else report.question_uid
        )
        msg = (req.custom_message or "").strip() or (
            f"你反馈的题目（{q_label}）已修正并热更新，感谢共建软考通关！"
        )
        notif = UserNotification(
            user_id=report.user_id,
            notif_type="errata_resolved",
            title="题库纠错已采纳并修复",
            message=msg,
            question_uid=report.question_uid,
            feedback_id=report.id,
            is_read=False,
            created_at=now,
        )
        db.add(notif)
        db.flush()
        notif_id = notif.id
        notification_sent = True

    db.commit()
    db.refresh(report)

    return AdminFeedbackResolveResponse(
        report=_feedback_to_dto(report, question),
        notification_sent=notification_sent,
        notification_id=notif_id,
    )
