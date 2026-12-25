"""SQLAlchemy 2.0 ORM models aligned with backend-rag-architecture.md."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from softexam_server.db import Base, BigIntPK, EmbeddingVector, JSONBCompat


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Chapter(Base):
    """Locked 1..15 golden pass order chapters (AGENTS.md Guardrail #2)."""

    __tablename__ = "chapters"

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    stage_no: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    stage_name: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    score_label: Mapped[str] = mapped_column(String(32), nullable=False)
    mindmap_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    pack_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class Topic(Base):
    """Micro-topics under each chapter with optional 1-screen cheat sheet."""

    __tablename__ = "topics"
    __table_args__ = (
        UniqueConstraint("chapter_id", "name", name="uq_topics_chapter_name"),
        Index("idx_topics_chapter", "chapter_id", "sort_order"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    chapter_id: Mapped[int] = mapped_column(
        SmallInteger, ForeignKey("chapters.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    importance: Mapped[str] = mapped_column(String(16), nullable=False, default="必背")
    cheat_sheet_md: Mapped[str | None] = mapped_column(Text, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class Question(Base):
    """Canonical question table supporting single-choice, multi-blank, and 2x2 formula grids."""

    __tablename__ = "questions"
    __table_args__ = (
        Index("idx_q_chapter_status", "chapter_id", "status"),
        Index("idx_q_session", "exam_session", "exam_no"),
    )

    uid: Mapped[str] = mapped_column(String(64), primary_key=True)
    chapter_id: Mapped[int] = mapped_column(
        SmallInteger, ForeignKey("chapters.id"), nullable=False
    )
    topic_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("topics.id", ondelete="SET NULL"), nullable=True
    )
    topic_name: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    importance: Mapped[str] = mapped_column(String(16), nullable=False, default="必背")
    source_name: Mapped[str] = mapped_column(String(64), nullable=False, default="语雀核心库")
    exam_session: Mapped[str | None] = mapped_column(String(32), nullable=True)
    exam_no: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    is_multi_blank: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    grid2x2: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    shared_stem: Mapped[str] = mapped_column(Text, nullable=False)
    code_block: Mapped[str | None] = mapped_column(Text, nullable=True)
    diagram_urls: Mapped[list[str]] = mapped_column(JSONBCompat, nullable=False, default=list)
    sub_questions: Mapped[list[dict[str, Any]]] = mapped_column(JSONBCompat, nullable=False)
    quality_flags: Mapped[list[str]] = mapped_column(JSONBCompat, nullable=False, default=list)
    source_pages: Mapped[list[int]] = mapped_column(JSONBCompat, nullable=False, default=list)
    analysis_image_urls: Mapped[list[str]] = mapped_column(
        JSONBCompat, nullable=False, default=list
    )
    merged_sessions: Mapped[list[str]] = mapped_column(JSONBCompat, nullable=False, default=list)
    ai_explain_cache: Mapped[str | None] = mapped_column(Text, nullable=True)
    stem_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="published")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class VocabCard(Base):
    """Chapter 15 bilingual CS English flashcard."""

    __tablename__ = "vocab_cards"

    uid: Mapped[str] = mapped_column(String(64), primary_key=True)
    chapter_id: Mapped[int] = mapped_column(
        SmallInteger, ForeignKey("chapters.id"), nullable=False, default=15
    )
    en: Mapped[str] = mapped_column(String(256), nullable=False)
    zh: Mapped[str] = mapped_column(String(256), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False, default="核心高频词")
    source_page: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class KnowledgeChunk(Base):
    """Textbook & merged-notes RAG knowledge chunks with dense vector embeddings."""

    __tablename__ = "knowledge_chunks"
    __table_args__ = (Index("idx_chunks_chapter_prio", "chapter_id", "source_priority"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    chunk_uid: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    source_type: Mapped[str] = mapped_column(String(24), nullable=False)
    source_priority: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=2)
    book_title: Mapped[str] = mapped_column(String(128), nullable=False)
    chapter_id: Mapped[int | None] = mapped_column(
        SmallInteger, ForeignKey("chapters.id"), nullable=True
    )
    section_path: Mapped[str] = mapped_column(String(256), nullable=False, default="")
    page_no: Mapped[int | None] = mapped_column(Integer, nullable=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(EmbeddingVector(1024), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class User(Base):
    """Registered WeChat user (guest mode operates client-side until on-demand wx.login)."""

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    openid: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    nickname: Mapped[str] = mapped_column(String(64), nullable=False, default="软考备考者")
    exam_target_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    study_mode: Mapped[str] = mapped_column(String(16), nullable=False, default="normal")
    weak_chapter_profile: Mapped[dict[str, Any]] = mapped_column(
        JSONBCompat, nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class UserQuestionProgress(Base):
    """Per-user per-question progress bound to immutable question_uid."""

    __tablename__ = "user_question_progress"
    __table_args__ = (Index("idx_uqp_user_review", "user_id", "next_review_at"),)

    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    question_uid: Mapped[str] = mapped_column(
        String(64), ForeignKey("questions.uid", ondelete="CASCADE"), primary_key=True
    )
    wrong_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    correct_streak: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    next_review_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    is_flagged: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_mastered: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_answer: Mapped[Any | None] = mapped_column(JSONBCompat, nullable=True)
    last_is_correct: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class UserDailyActivity(Base):
    """Daily aggregated activity supporting 365-day GitHub-style heatmap + gold mock days."""

    __tablename__ = "user_daily_activity"

    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    study_date: Mapped[date] = mapped_column(Date, primary_key=True)
    solved_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    correct_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    mock_score: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    top_chapter_id: Mapped[int | None] = mapped_column(
        SmallInteger, ForeignKey("chapters.id"), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class SyncEvent(Base):
    """Strict idempotency log keyed by client_event_id for offline queue replay."""

    __tablename__ = "sync_events"
    __table_args__ = (Index("idx_sync_events_user", "user_id", "created_at"),)

    client_event_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    question_uid: Mapped[str | None] = mapped_column(String(64), nullable=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONBCompat, nullable=False, default=dict)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


class SeasonArchive(Base):
    """Cross-season retake archive snapshot preserving 15-chapter weakness profile."""

    __tablename__ = "season_archives"
    __table_args__ = (Index("idx_season_archives_user", "user_id", "archived_at"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    season_label: Mapped[str] = mapped_column(String(64), nullable=False)
    archived_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    summary_stats: Mapped[dict[str, Any]] = mapped_column(
        JSONBCompat, nullable=False, default=dict
    )
    weak_chapter_profile: Mapped[dict[str, Any]] = mapped_column(
        JSONBCompat, nullable=False, default=dict
    )
    progress_snapshot: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONBCompat, nullable=False, default=list
    )
    activity_snapshot: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONBCompat, nullable=False, default=list
    )


class RagExplainCache(Base):
    """Pre-generated cached textbook-grounded explanation per (question_uid, followup_key)."""

    __tablename__ = "rag_explain_cache"

    question_uid: Mapped[str] = mapped_column(
        String(64), ForeignKey("questions.uid", ondelete="CASCADE"), primary_key=True
    )
    followup_key: Mapped[str] = mapped_column(String(24), primary_key=True, default="default")
    answer_markdown: Mapped[str] = mapped_column(Text, nullable=False)
    citations: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONBCompat, nullable=False, default=list
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False, default="local")
    model_name: Mapped[str] = mapped_column(
        String(64), nullable=False, default="grounded-template-v1"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class FeedbackReport(Base):
    """User-submitted question errata reports for split-screen proofing & hotfix."""

    __tablename__ = "feedback_reports"
    __table_args__ = (Index("idx_feedback_status", "status", "created_at"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    user_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    question_uid: Mapped[str] = mapped_column(String(64), nullable=False)
    report_type: Mapped[str] = mapped_column(String(32), nullable=False)
    detail: Mapped[str] = mapped_column(Text, nullable=False)
    suggested_answer: Mapped[str | None] = mapped_column(String(32), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    resolution_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class UserNotification(Base):
    """Lightweight user notifications (errata resolved thank-you & hot-update notices)."""

    __tablename__ = "user_notifications"
    __table_args__ = (Index("idx_user_notif_user_read", "user_id", "is_read", "created_at"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    notif_type: Mapped[str] = mapped_column(String(32), nullable=False, default="errata_resolved")
    title: Mapped[str] = mapped_column(String(128), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    question_uid: Mapped[str | None] = mapped_column(String(64), nullable=True)
    feedback_id: Mapped[int | None] = mapped_column(BigIntPK, nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SubscribeQuota(Base):
    """WeChat one-time subscription message authorization quota per user & template."""

    __tablename__ = "subscribe_quotas"

    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    template_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    remaining_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_authorized_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    last_sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class PublishRelease(Base):
    """Canary and production pack release records for delta hot updates & rollback."""

    __tablename__ = "publish_releases"
    __table_args__ = (Index("idx_publish_channel_active", "channel", "is_active", "created_at"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    channel: Mapped[str] = mapped_column(String(24), nullable=False)
    global_version: Mapped[str] = mapped_column(String(32), nullable=False)
    min_client_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0.0")
    release_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    manifest_payload: Mapped[dict[str, Any]] = mapped_column(JSONBCompat, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
