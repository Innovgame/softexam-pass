"""Idempotent offline progress sync, cross-season retake reset, and 365-day heatmap router."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from softexam_server.config import CHAPTER_REGISTRY
from softexam_server.deps import get_current_user, get_db
from softexam_server.models import (
    Question,
    SeasonArchive,
    SyncEvent,
    User,
    UserDailyActivity,
    UserQuestionProgress,
)
from softexam_server.schemas import (
    HeatmapResponse,
    ProgressRecordDTO,
    ProgressSyncRequest,
    ProgressSyncResponse,
    ResetSeasonRequest,
    ResetSeasonResponse,
)

router = APIRouter(prefix="/api/v1/progress", tags=["progress"])

_EBBINGHAUS_DAYS = (1, 2, 4, 7, 15)


def _next_review(now: datetime, streak: int, is_mastered: bool) -> datetime | None:
    if is_mastered:
        return None
    idx = min(max(0, streak), len(_EBBINGHAUS_DAYS) - 1)
    return now + timedelta(days=_EBBINGHAUS_DAYS[idx])


def _ensure_aware(dt: datetime | None, fallback: datetime) -> datetime:
    if dt is None:
        return fallback
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _upsert_daily_activity(
    db: Session,
    *,
    user_id: str,
    study_date: date,
    solved_delta: int = 0,
    correct_delta: int = 0,
    mock_score: int | None = None,
    top_chapter_id: int | None = None,
) -> None:
    act = db.get(UserDailyActivity, (user_id, study_date))
    if act is None:
        act = UserDailyActivity(
            user_id=user_id,
            study_date=study_date,
            solved_count=max(0, solved_delta),
            correct_count=min(max(0, solved_delta), max(0, correct_delta)),
            mock_score=mock_score,
            top_chapter_id=top_chapter_id,
        )
        db.add(act)
        db.flush()
    else:
        act.solved_count += max(0, solved_delta)
        act.correct_count = min(act.solved_count, act.correct_count + max(0, correct_delta))
        if mock_score is not None:
            act.mock_score = (
                mock_score if act.mock_score is None else max(act.mock_score, mock_score)
            )
        if top_chapter_id is not None:
            act.top_chapter_id = top_chapter_id


@router.post("/sync", response_model=ProgressSyncResponse)
def sync_progress(
    req: ProgressSyncRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProgressSyncResponse:
    now = datetime.now(timezone.utc)
    accepted_count = 0
    duplicate_event_ids: list[str] = []
    skipped_unknown_questions: list[str] = []

    for ev in req.events:
        # Strict idempotency by client_event_id
        if db.get(SyncEvent, ev.client_event_id) is not None:
            duplicate_event_ids.append(ev.client_event_id)
            continue

        ev_time = _ensure_aware(ev.occurred_at, now)
        ev_date = ev.study_date or ev_time.date()

        db.add(
            SyncEvent(
                client_event_id=ev.client_event_id,
                user_id=user.id,
                event_type=ev.event_type,
                question_uid=ev.question_uid,
                payload=ev.model_dump(mode="json"),
                occurred_at=ev_time,
            )
        )
        db.flush()

        if ev.event_type == "mock_submit":
            _upsert_daily_activity(
                db,
                user_id=user.id,
                study_date=ev_date,
                solved_delta=ev.solved_delta or 0,
                correct_delta=ev.correct_delta or 0,
                mock_score=ev.mock_score,
                top_chapter_id=ev.chapter_id,
            )
            accepted_count += 1
            continue

        # Answer or flag event tied to immutable question_uid
        if not ev.question_uid:
            accepted_count += 1
            continue

        question = db.get(Question, ev.question_uid)
        if question is None:
            skipped_unknown_questions.append(ev.question_uid)
            continue

        prog = db.get(UserQuestionProgress, (user.id, question.uid))
        if prog is None:
            prog = UserQuestionProgress(
                user_id=user.id,
                question_uid=question.uid,
                wrong_count=0,
                correct_streak=0,
                is_flagged=False,
                is_mastered=False,
                updated_at=ev_time,
            )
            db.add(prog)
            db.flush()

        if ev.event_type == "answer":
            if ev.is_correct is True:
                prog.correct_streak += 1
                prog.is_mastered = prog.correct_streak >= 3
                prog.last_is_correct = True
            elif ev.is_correct is False:
                prog.wrong_count += 1
                prog.correct_streak = 0
                prog.is_mastered = False
                prog.last_is_correct = False
            if ev.selected_answer is not None:
                prog.last_answer = ev.selected_answer
            prog.next_review_at = _next_review(ev_time, prog.correct_streak, prog.is_mastered)
            prog.updated_at = ev_time

            _upsert_daily_activity(
                db,
                user_id=user.id,
                study_date=ev_date,
                solved_delta=1,
                correct_delta=1 if ev.is_correct else 0,
                mock_score=ev.mock_score,
                top_chapter_id=ev.chapter_id or question.chapter_id,
            )

        if ev.is_flagged is not None:
            prog.is_flagged = ev.is_flagged
            prog.updated_at = ev_time

        accepted_count += 1

    db.commit()

    stmt = select(UserQuestionProgress).where(UserQuestionProgress.user_id == user.id)
    if req.since is not None:
        stmt = stmt.where(UserQuestionProgress.updated_at >= _ensure_aware(req.since, now))
    rows = db.scalars(stmt).all()

    server_progress = [
        ProgressRecordDTO(
            question_uid=r.question_uid,
            wrong_count=r.wrong_count,
            correct_streak=r.correct_streak,
            next_review_at=r.next_review_at,
            is_flagged=r.is_flagged,
            is_mastered=r.is_mastered,
            last_answer=r.last_answer,
            last_is_correct=r.last_is_correct,
            updated_at=r.updated_at,
        )
        for r in rows
    ]

    return ProgressSyncResponse(
        accepted_count=accepted_count,
        duplicate_event_ids=duplicate_event_ids,
        skipped_unknown_questions=skipped_unknown_questions,
        server_time=now,
        server_progress=server_progress,
    )


@router.post("/reset-season", response_model=ResetSeasonResponse)
def reset_season(
    req: ResetSeasonRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResetSeasonResponse:
    """Archive current season snapshot, preserve 15-chapter weakness profile, reset active queues."""
    now = datetime.now(timezone.utc)
    season_label = req.season_label or f"{now.year}-{'H1' if now.month <= 6 else 'H2'}"

    progress_rows = db.execute(
        select(UserQuestionProgress, Question.chapter_id)
        .join(Question, Question.uid == UserQuestionProgress.question_uid)
        .where(UserQuestionProgress.user_id == user.id)
    ).all()

    activity_rows = db.scalars(
        select(UserDailyActivity)
        .where(UserDailyActivity.user_id == user.id)
        .order_by(UserDailyActivity.study_date)
    ).all()

    # Build/merge 15-chapter weakness profile
    prev_profile: dict[str, Any] = dict(user.weak_chapter_profile or {})
    chapter_stats: dict[int, dict[str, int]] = {
        cid: {"attempted": 0, "wrong_total": 0, "mastered": 0}
        for cid in CHAPTER_REGISTRY
    }

    progress_snapshot: list[dict[str, Any]] = []
    for prog, cid in progress_rows:
        st = chapter_stats[cid]
        st["attempted"] += 1
        st["wrong_total"] += prog.wrong_count
        if prog.is_mastered:
            st["mastered"] += 1
        progress_snapshot.append(
            {
                "question_uid": prog.question_uid,
                "chapter_id": cid,
                "wrong_count": prog.wrong_count,
                "correct_streak": prog.correct_streak,
                "is_flagged": prog.is_flagged,
                "is_mastered": prog.is_mastered,
            }
        )

    merged_profile: dict[str, Any] = {}
    for cid, meta in CHAPTER_REGISTRY.items():
        key = str(cid)
        st = chapter_stats[cid]
        prev = prev_profile.get(key) if isinstance(prev_profile.get(key), dict) else {}

        prev_attempts = int(prev.get("attempted", 0))
        prev_wrongs = int(prev.get("wrong_total", 0))
        prev_mastered = int(prev.get("mastered", 0))

        total_attempts = prev_attempts + st["attempted"]
        total_wrongs = prev_wrongs + st["wrong_total"]
        total_mastered = prev_mastered + st["mastered"]

        if total_attempts > 0:
            weakness_score = round(
                min(100.0, (total_wrongs / max(1, total_attempts)) * 55.0 + (1.0 - total_mastered / total_attempts) * 45.0),
                1,
            )
        else:
            weakness_score = float(prev.get("weakness_score", 0.0))

        merged_profile[key] = {
            "chapter_id": cid,
            "name": meta.name,
            "stage_no": meta.stage_no,
            "attempted": total_attempts,
            "wrong_total": total_wrongs,
            "mastered": total_mastered,
            "weakness_score": weakness_score,
        }

    activity_snapshot = [
        {
            "study_date": a.study_date.isoformat(),
            "solved_count": a.solved_count,
            "correct_count": a.correct_count,
            "mock_score": a.mock_score,
            "top_chapter_id": a.top_chapter_id,
        }
        for a in activity_rows
    ]

    summary_stats = {
        "total_questions_practiced": len(progress_rows),
        "total_mastered": sum(1 for p, _ in progress_rows if p.is_mastered),
        "total_wrong_events": sum(p.wrong_count for p, _ in progress_rows),
        "active_days": len(activity_rows),
        "best_mock_score": max(
            (a.mock_score for a in activity_rows if a.mock_score is not None),
            default=None,
        ),
    }

    archive = SeasonArchive(
        user_id=user.id,
        season_label=season_label,
        archived_at=now,
        summary_stats=summary_stats,
        weak_chapter_profile=merged_profile,
        progress_snapshot=progress_snapshot,
        activity_snapshot=activity_snapshot,
    )
    db.add(archive)

    # Preserve 15-chapter weakness profile on User, reset active practice/review queue
    user.weak_chapter_profile = merged_profile
    db.execute(delete(UserQuestionProgress).where(UserQuestionProgress.user_id == user.id))
    if req.clear_daily_activity:
        db.execute(delete(UserDailyActivity).where(UserDailyActivity.user_id == user.id))

    db.commit()
    db.refresh(archive)

    return ResetSeasonResponse(
        archive_id=archive.id,
        season_label=season_label,
        archived_progress_count=len(progress_rows),
        archived_activity_days=len(activity_rows),
        weak_chapter_profile=merged_profile,
        reset_at=now,
    )


@router.get("/heatmap", response_model=HeatmapResponse)
def get_activity_heatmap(
    range_mode: str = Query(default="rolling_365", alias="range"),
    year: int | None = Query(default=None, ge=2020, le=2100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> HeatmapResponse:
    """Return 365-day or full-year daily activity heatmap (compact tuple format < 3 KB gzipped)."""
    today = datetime.now(timezone.utc).date()
    if year is not None:
        start_date = date(year, 1, 1)
        end_date = date(year, 12, 31)
        range_label = f"year_{year}"
    elif range_mode == "rolling_365":
        end_date = today
        start_date = today - timedelta(days=364)
        range_label = "rolling_365"
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported range parameter; use range=rolling_365 or year=YYYY",
        )

    rows = db.scalars(
        select(UserDailyActivity)
        .where(
            UserDailyActivity.user_id == user.id,
            UserDailyActivity.study_date >= start_date,
            UserDailyActivity.study_date <= end_date,
        )
        .order_by(UserDailyActivity.study_date)
    ).all()

    total_solved = 0
    total_correct = 0
    mock_days = 0
    active_dates: set[date] = set()
    days_out: list[list[int | None]] = []

    for r in rows:
        if r.solved_count <= 0 and r.mock_score is None:
            continue
        offset = (r.study_date - start_date).days
        total_solved += r.solved_count
        total_correct += r.correct_count
        if r.mock_score is not None:
            mock_days += 1
        active_dates.add(r.study_date)
        days_out.append([offset, r.solved_count, r.correct_count, r.mock_score, r.top_chapter_id])

    # Compute streaks
    longest_streak = 0
    run = 0
    prev_d: date | None = None
    for d in sorted(active_dates):
        if prev_d is not None and (d - prev_d).days == 1:
            run += 1
        else:
            run = 1
        longest_streak = max(longest_streak, run)
        prev_d = d

    current_streak = 0
    cursor = min(today, end_date)
    if cursor not in active_dates and (cursor - timedelta(days=1)) in active_dates:
        cursor = cursor - timedelta(days=1)
    while cursor in active_dates:
        current_streak += 1
        cursor -= timedelta(days=1)

    return HeatmapResponse(
        range=range_label,
        startDate=start_date.isoformat(),
        endDate=end_date.isoformat(),
        totalSolved=total_solved,
        totalCorrect=total_correct,
        activeDays=len(active_dates),
        currentStreak=current_streak,
        longestStreak=longest_streak,
        mockDaysCount=mock_days,
        days=days_out,
    )
