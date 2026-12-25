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


# ==============================================================================
# User Notifications (/api/v1/notifications)
# ==============================================================================


class UserNotificationDTO(BaseModel):
    id: int
    notif_type: str
    title: str
    message: str
    question_uid: str | None = None
    feedback_id: int | None = None
    is_read: bool
    created_at: datetime
    read_at: datetime | None = None


class UserNotificationsResponse(BaseModel):
    unread_count: int
    items: list[UserNotificationDTO] = Field(default_factory=list)


# ==============================================================================
# Admin Proofing, Import, Publish/Rollback & Feedback Resolution (/api/v1/admin/*)
# ==============================================================================


class AdminQuestionDTO(BaseModel):
    uid: str
    chapter_id: int
    chapter_name: str
    topic_name: str
    importance: str
    source_name: str
    exam_session: str | None = None
    exam_no: int | None = None
    is_multi_blank: bool = False
    grid2x2: bool = False
    shared_stem: str
    code_block: str | None = None
    diagram_urls: list[str] = Field(default_factory=list)
    analysis_image_urls: list[str] = Field(default_factory=list)
    source_pages: list[int] = Field(default_factory=list)
    sub_questions: list[dict[str, Any]] = Field(default_factory=list)
    quality_flags: list[str] = Field(default_factory=list)
    status: str
    version: int
    updated_at: datetime


class AdminQuestionListResponse(BaseModel):
    total: int
    page: int
    page_size: int
    status_counts: dict[str, int] = Field(default_factory=dict)
    items: list[AdminQuestionDTO] = Field(default_factory=list)


class AdminQuestionPatchRequest(BaseModel):
    topic_name: str | None = Field(default=None, max_length=128)
    importance: str | None = Field(default=None, max_length=16)
    exam_session: str | None = Field(default=None, max_length=32)
    exam_no: int | None = Field(default=None, ge=1, le=200)
    is_multi_blank: bool | None = None
    grid2x2: bool | None = None
    shared_stem: str | None = None
    code_block: str | None = None
    sub_questions: list[dict[str, Any]] | None = None
    quality_flags: list[str] | None = None
    status: Literal["draft", "published", "archived"] | None = None


class AdminImportDuplicateHit(BaseModel):
    incoming_index: int
    matched_uid: str
    reason: Literal["exact_stem_hash", "vector_similarity"]
    similarity: float
    stem_excerpt: str


class AdminImportResponse(BaseModel):
    received_count: int
    imported_count: int
    published_count: int
    draft_count: int
    exact_duplicate_count: int
    suspected_duplicate_count: int
    imported_uids: list[str] = Field(default_factory=list)
    exact_duplicates: list[AdminImportDuplicateHit] = Field(default_factory=list)
    suspected_duplicates: list[AdminImportDuplicateHit] = Field(default_factory=list)


class AdminPublishRequest(BaseModel):
    mode: Literal["canary", "production", "rollback"]
    target_version: str | None = Field(default=None, max_length=32)
    release_notes: str = Field(default="", max_length=500)
    min_client_version: str = Field(default="1.0.0", max_length=32)
    channel: Literal["production", "canary"] = "production"


class AdminPublishResponse(BaseModel):
    mode: Literal["canary", "production", "rollback"]
    channel: Literal["production", "canary"]
    global_version: str
    previous_version: str | None = None
    chapter_count: int
    total_published_questions: int
    manifest_bytes: int
    retained_snapshots: list[str] = Field(default_factory=list)
    elapsed_ms: float
    manifest: SyncManifestResponse


class AdminReleaseItemDTO(BaseModel):
    id: int
    channel: str
    global_version: str
    min_client_version: str
    release_notes: str
    chapter_count: int
    is_active: bool
    has_disk_snapshot: bool
    created_at: datetime


class AdminReleasesResponse(BaseModel):
    active_production_version: str | None = None
    active_canary_version: str | None = None
    retained_disk_snapshots: list[str] = Field(default_factory=list)
    releases: list[AdminReleaseItemDTO] = Field(default_factory=list)


class AdminFeedbackItemDTO(BaseModel):
    id: int
    user_id: str | None = None
    question_uid: str
    chapter_id: int | None = None
    topic_name: str = ""
    stem_excerpt: str = ""
    report_type: str
    detail: str
    suggested_answer: str | None = None
    status: str
    resolution_note: str | None = None
    created_at: datetime
    resolved_at: datetime | None = None


class AdminFeedbackListResponse(BaseModel):
    total: int
    pending_count: int
    items: list[AdminFeedbackItemDTO] = Field(default_factory=list)


class AdminFeedbackResolveRequest(BaseModel):
    status: Literal["resolved", "dismissed"] = "resolved"
    resolution_note: str = Field(default="", max_length=500)
    notify_user: bool = True
    custom_message: str | None = Field(default=None, max_length=500)


class AdminFeedbackResolveResponse(BaseModel):
    report: AdminFeedbackItemDTO
    notification_sent: bool
    notification_id: int | None = None
