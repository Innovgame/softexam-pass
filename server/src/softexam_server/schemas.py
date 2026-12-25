"""Pydantic v2 request/response schemas for all /api/v1 endpoints."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


# ==============================================================================
# Health
# ==============================================================================


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    database: str
    chapters_count: int
    questions_count: int
    knowledge_chunks_count: int


# ==============================================================================
# Auth & Atomic Guest Merge (/api/v1/auth/wx-login)
# ==============================================================================


class GuestProgressItem(BaseModel):
    question_uid: str = Field(..., min_length=4, max_length=64)
    wrong_count: int = Field(default=0, ge=0)
    correct_streak: int = Field(default=0, ge=0)
    is_flagged: bool = False
    is_mastered: bool = False
    last_answer: Any | None = None
    last_is_correct: bool | None = None
    updated_at: datetime | None = None


class GuestDailyActivityItem(BaseModel):
    study_date: date
    solved_count: int = Field(default=0, ge=0)
    correct_count: int = Field(default=0, ge=0)
    mock_score: int | None = Field(default=None, ge=0, le=75)
    top_chapter_id: int | None = Field(default=None, ge=1, le=15)


class WxLoginRequest(BaseModel):
    code: str = Field(..., min_length=1, max_length=128)
    nickname: str | None = Field(default=None, max_length=64)
    exam_target_date: date | None = None
    study_mode: Literal["normal", "sprint"] | None = None
    merge_id: str | None = Field(
        default=None,
        max_length=128,
        description="Optional idempotency key preventing duplicate guest merge on retries",
    )
    guest_progress: list[GuestProgressItem] = Field(default_factory=list)
    guest_daily_activity: list[GuestDailyActivityItem] = Field(default_factory=list)


class UserProfileDTO(BaseModel):
    id: str
    openid: str
    nickname: str
    exam_target_date: date | None = None
    study_mode: str = "normal"
    weak_chapter_profile: dict[str, Any] = Field(default_factory=dict)


class GuestMergeSummary(BaseModel):
    progress_merged: int = 0
    progress_skipped_unknown: int = 0
    activity_merged: int = 0
    skipped_duplicate_merge: bool = False


class WxLoginResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    user: UserProfileDTO
    merged_summary: GuestMergeSummary


# ==============================================================================
# Delta Sync Manifest (/api/v1/sync/manifest)
# ==============================================================================


class ManifestChapterDTO(BaseModel):
    chapterId: int
    version: int
    questionCount: int
    sha256: str
    bundleUrl: str


class ManifestVocabDTO(BaseModel):
    version: int
    cardCount: int
    sha256: str
    bundleUrl: str


class SyncManifestResponse(BaseModel):
    globalVersion: str
    minClientVersion: str = "1.0.0"
    channel: Literal["production", "canary"] = "production"
    releaseNotes: str = ""
    chapters: list[ManifestChapterDTO] = Field(default_factory=list)
    vocab: ManifestVocabDTO | None = None


# ==============================================================================
# Offline Progress Sync & Season Reset (/api/v1/progress/*)
# ==============================================================================


class ProgressSyncEventIn(BaseModel):
    client_event_id: str = Field(..., min_length=4, max_length=128)
    event_type: Literal["answer", "flag", "mock_submit"] = "answer"
    question_uid: str | None = Field(default=None, max_length=64)
    is_correct: bool | None = None
    selected_answer: Any | None = None
    is_flagged: bool | None = None
    study_date: date | None = None
    mock_score: int | None = Field(default=None, ge=0, le=75)
    chapter_id: int | None = Field(default=None, ge=1, le=15)
    solved_delta: int | None = Field(default=None, ge=0)
    correct_delta: int | None = Field(default=None, ge=0)
    occurred_at: datetime | None = None


class ProgressSyncRequest(BaseModel):
    events: list[ProgressSyncEventIn] = Field(default_factory=list)
    since: datetime | None = None


class ProgressRecordDTO(BaseModel):
    question_uid: str
    wrong_count: int
    correct_streak: int
    next_review_at: datetime | None = None
    is_flagged: bool
    is_mastered: bool
    last_answer: Any | None = None
    last_is_correct: bool | None = None
    updated_at: datetime


class ProgressSyncResponse(BaseModel):
    accepted_count: int
    duplicate_event_ids: list[str] = Field(default_factory=list)
    skipped_unknown_questions: list[str] = Field(default_factory=list)
    server_time: datetime
    server_progress: list[ProgressRecordDTO] = Field(default_factory=list)


class ResetSeasonRequest(BaseModel):
    season_label: str | None = Field(default=None, max_length=64)
    clear_daily_activity: bool = False


class ResetSeasonResponse(BaseModel):
    archive_id: int
    season_label: str
    archived_progress_count: int
    archived_activity_days: int
    weak_chapter_profile: dict[str, Any]
    reset_at: datetime


# ==============================================================================
# 365-Day Heatmap (/api/v1/progress/heatmap) — Compact for <3KB gzipped
# ==============================================================================


class HeatmapResponse(BaseModel):
    range: str
    startDate: str
    endDate: str
    totalSolved: int
    totalCorrect: int
    activeDays: int
    currentStreak: int
    longestStreak: int
    mockDaysCount: int
    # Tuple format per active day: [day_offset_from_start, solved, correct, mock_score_or_null, top_chapter_id_or_null]
    columns: list[str] = Field(default_factory=lambda: ["o", "s", "c", "m", "ch"])
    days: list[list[int | None]] = Field(default_factory=list)


# ==============================================================================
# Compliant Textbook RAG Explain (/api/v1/rag/explain) — NO free chat!
# ==============================================================================


FollowupKey = Literal["default", "pitfall", "example"]


class RagExplainRequest(BaseModel):
    """Strictly rejects arbitrary free-chat fields (extra='forbid') per WeChat compliance."""

    model_config = ConfigDict(extra="forbid")

    question_uid: str = Field(..., min_length=4, max_length=64)
    followup: FollowupKey = "default"
    user_selected_option: str | None = Field(default=None, max_length=16)
    force_refresh: bool = False


class CitationItem(BaseModel):
    index: int
    source_type: str
    book_title: str
    chapter_id: int | None = None
    section_path: str
    page_no: int | None = None
    excerpt: str
    score: float = 0.0


class RagExplainResponse(BaseModel):
    question_uid: str
    followup: FollowupKey
    answer_markdown: str
    citations: list[CitationItem]
    cache_hit: bool
    provider: str
    model_name: str
    generated_at: datetime


# ==============================================================================
# Unified Search (/api/v1/search/unified) — 一搜三得
# ==============================================================================


class SearchChunkHit(BaseModel):
    chunk_uid: str
    source_type: str
    book_title: str
    chapter_id: int | None = None
    section_path: str
    page_no: int | None = None
    snippet: str
    score: float


class SearchTopicHit(BaseModel):
    topic_id: int
    chapter_id: int
    chapter_name: str
    name: str
    importance: str
    cheat_sheet_excerpt: str = ""
    score: float


class SearchQuestionHit(BaseModel):
    uid: str
    chapter_id: int
    topic_name: str
    exam_session: str | None = None
    exam_no: int | None = None
    is_multi_blank: bool = False
    shared_stem_excerpt: str
    score: float


class UnifiedSearchResponse(BaseModel):
    query: str
    chapter_id: int | None = None
    textbook_chunks: list[SearchChunkHit] = Field(default_factory=list)
    topics: list[SearchTopicHit] = Field(default_factory=list)
    questions: list[SearchQuestionHit] = Field(default_factory=list)


# ==============================================================================
# Feedback Errata Report (/api/v1/feedback/report)
# ==============================================================================


class FeedbackReportRequest(BaseModel):
    question_uid: str = Field(..., min_length=4, max_length=64)
    report_type: Literal[
        "typo", "answer_dispute", "analysis_unclear", "diagram_broken", "other"
    ]
    detail: str = Field(..., min_length=2, max_length=2000)
    suggested_answer: str | None = Field(default=None, max_length=32)


class FeedbackReportResponse(BaseModel):
    id: int
    question_uid: str
    report_type: str
    status: str
    created_at: datetime


# ==============================================================================
# WeChat Subscription Quota (/api/v1/notify/subscribe)
# ==============================================================================


class NotifySubscribeRequest(BaseModel):
    template_id: str = Field(..., min_length=4, max_length=128)
    count_delta: int = Field(default=1, ge=1, le=20)


class NotifySubscribeResponse(BaseModel):
    template_id: str
    remaining_count: int
    last_authorized_at: datetime
