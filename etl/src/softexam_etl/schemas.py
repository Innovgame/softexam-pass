"""Canonical Pydantic v2 schemas aligned with design-system/backend-rag-architecture.md."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


ImportanceLevel = Literal["必背", "了解"]
QuestionStatus = Literal["published", "draft", "archived"]
AnswerLetter = Literal["A", "B", "C", "D"]


class SubQuestion(BaseModel):
    """A single selectable blank inside a question (1 for single-choice, >=2 for multi-blank)."""

    model_config = ConfigDict(extra="forbid")

    label: str = Field(..., description="Original exam blank label, e.g. '51' or '55'")
    options: list[str] = Field(
        default_factory=list,
        description="Four option texts (A/B/C/D) without leading letter prefixes",
    )
    option_images: list[str] = Field(
        default_factory=list,
        description="Optional relative WebP paths for formula/diagram options (e.g. 2x2 grid)",
    )
    answer: AnswerLetter | None = Field(
        default=None, description="Verified canonical answer letter A/B/C/D"
    )
    analysis: str = Field(default="", description="Aligned official/note explanation text")

    @field_validator("label")
    @classmethod
    def _clean_label(cls, v: str) -> str:
        return v.strip()

    @field_validator("answer", mode="before")
    @classmethod
    def _normalize_answer(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = str(v).strip().upper()
        return cleaned or None


class Question(BaseModel):
    """Canonical question record shared by ETL packs, PostgreSQL DB, and Mini Program."""

    model_config = ConfigDict(extra="forbid")

    uid: str = Field(..., min_length=8, max_length=64, description="Immutable stable question_uid")
    chapter_id: int = Field(..., ge=1, le=15, description="Golden pass order chapter id 1..15")
    topic_name: str = Field(..., min_length=1, max_length=128, description="H2 micro-topic name")
    importance: ImportanceLevel = Field(default="必背", description="必背 | 了解")
    source_name: str = Field(default="语雀核心库", max_length=64)
    exam_session: str | None = Field(
        default=None, max_length=32, description="Exam session, e.g. '2009年上半年'"
    )
    exam_no: int | None = Field(
        default=None, ge=1, le=75, description="First blank original exam number 1..75"
    )
    is_multi_blank: bool = Field(
        default=False, description="True when shared_stem spans >=2 sub_questions"
    )
    grid2x2: bool = Field(
        default=False,
        description="True when options are rendered as a 2x2 formula/table image grid",
    )
    shared_stem: str = Field(..., min_length=1, description="Clean stem or shared background text")
    code_block: str | None = Field(
        default=None, description="Optional pseudo-code/SQL block extracted from stem"
    )
    diagram_urls: list[str] = Field(
        default_factory=list, description="Relative WebP asset paths for stem figures/tables"
    )
    sub_questions: list[SubQuestion] = Field(..., min_length=1)
    stem_hash: str = Field(
        ...,
        min_length=64,
        max_length=64,
        pattern=r"^[0-9a-f]{64}$",
        description="SHA-256 fingerprint of normalized stem for exact dedup",
    )
    status: QuestionStatus = Field(default="published", description="published | draft | archived")
    quality_flags: list[str] = Field(
        default_factory=list,
        description="Machine-generated audit flags routing imperfect records to draft review",
    )
    source_pages: list[int] = Field(
        default_factory=list, description="1-based source PDF pages in questions PDF"
    )
    analysis_image_urls: list[str] = Field(
        default_factory=list,
        description="Relative WebP paths of source analysis screenshots for split-screen proofing",
    )
    merged_sessions: list[str] = Field(
        default_factory=list,
        description="Additional exam sessions where an exact duplicate of this question appeared",
    )


class TopicSummary(BaseModel):
    """Micro-topic outline within a chapter pack."""

    model_config = ConfigDict(extra="forbid")

    name: str
    importance: ImportanceLevel = "必背"
    question_count: int = Field(ge=0)
    sort_order: int = Field(ge=0)


class ChapterBundle(BaseModel):
    """Per-chapter static pack payload serialized into chXX_vN.json.gz."""

    model_config = ConfigDict(extra="forbid")

    chapter_id: int = Field(..., ge=1, le=15)
    stage_no: int = Field(..., ge=1, le=5)
    name: str
    score_label: str
    version: int = Field(default=1, ge=1)
    mindmap_urls: list[str] = Field(default_factory=list)
    topics: list[TopicSummary] = Field(default_factory=list)
    questions: list[Question] = Field(default_factory=list)


class VocabCard(BaseModel):
    """Single bilingual CS English flashcard from Chapter 15."""

    model_config = ConfigDict(extra="forbid")

    uid: str = Field(..., min_length=8, max_length=64)
    en: str = Field(..., min_length=1)
    zh: str = Field(..., min_length=1)
    category: str = Field(default="核心高频词")
    source_page: int = Field(..., ge=1)


class VocabBundle(BaseModel):
    """Chapter 15 Computer Science English SOP & vocabulary flashcard bundle."""

    model_config = ConfigDict(extra="forbid")

    chapter_id: Literal[15] = 15
    name: str = "计算机专业英语"
    score_label: str = "固定5分"
    version: int = Field(default=1, ge=1)
    intro_notes: list[str] = Field(default_factory=list)
    sop_tips: list[str] = Field(default_factory=list)
    sop_steps: list[str] = Field(default_factory=list)
    cards: list[VocabCard] = Field(default_factory=list)


class ManifestChapterEntry(BaseModel):
    """Single chapter delta-sync entry in manifest.json."""

    model_config = ConfigDict(extra="forbid")

    chapterId: int = Field(..., ge=1, le=15)
    name: str
    stageNo: int = Field(..., ge=1, le=5)
    version: int = Field(..., ge=1)
    questionCount: int = Field(..., ge=0)
    publishedCount: int = Field(..., ge=0)
    draftCount: int = Field(..., ge=0)
    sha256: str = Field(..., pattern=r"^[0-9a-f]{64}$")
    sizeBytes: int = Field(..., ge=0)
    bundleUrl: str


class ManifestVocabEntry(BaseModel):
    """Chapter 15 vocab entry in manifest.json."""

    model_config = ConfigDict(extra="forbid")

    version: int = Field(..., ge=1)
    cardCount: int = Field(..., ge=0)
    sha256: str = Field(..., pattern=r"^[0-9a-f]{64}$")
    sizeBytes: int = Field(..., ge=0)
    bundleUrl: str


class SyncManifest(BaseModel):
    """Delta-sync manifest aligned with GET /api/v1/sync/manifest contract."""

    model_config = ConfigDict(extra="forbid")

    globalVersion: str
    minClientVersion: str = "1.0.0"
    releaseNotes: str = ""
    generatedAt: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
    )
    chapters: list[ManifestChapterEntry] = Field(default_factory=list)
    vocab: ManifestVocabEntry | None = None


class ChapterAuditReport(BaseModel):
    """Per-chapter ETL quality and deduplication statistics."""

    model_config = ConfigDict(extra="forbid")

    chapter_id: int
    name: str
    total_raw_questions: int = 0
    total_questions: int = 0
    topic_count: int = 0
    multi_blank_count: int = 0
    grid2x2_count: int = 0
    published_count: int = 0
    draft_count: int = 0
    exact_duplicates_merged: int = 0
    suspected_duplicates_flagged: int = 0
    diagram_assets_count: int = 0
    mindmap_assets_count: int = 0
    quality_flag_breakdown: dict[str, int] = Field(default_factory=dict)
    duplicate_pairs: list[dict[str, str | float]] = Field(default_factory=list)


class VocabAuditReport(BaseModel):
    """Chapter 15 vocab extraction summary."""

    model_config = ConfigDict(extra="forbid")

    chapter_id: int = 15
    name: str = "计算机专业英语"
    sop_tips_count: int = 0
    sop_steps_count: int = 0
    total_cards: int = 0
    duplicates_removed: int = 0
    pages_processed: int = 0


class ETLReport(BaseModel):
    """Top-level audit report written to data/processed/reports/etl_report.json."""

    model_config = ConfigDict(extra="forbid")

    generated_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
    )
    global_version: str
    chapters_processed: list[int] = Field(default_factory=list)
    chapter_reports: list[ChapterAuditReport] = Field(default_factory=list)
    vocab_report: VocabAuditReport | None = None
