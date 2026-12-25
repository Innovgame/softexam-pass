"""WeChat login + atomic guest progress & daily activity merge router."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from softexam_server.config import ServerSettings
from softexam_server.deps import get_app_settings, get_db
from softexam_server.models import (
    Question,
    SyncEvent,
    User,
    UserDailyActivity,
    UserQuestionProgress,
)
from softexam_server.schemas import (
    GuestMergeSummary,
    UserProfileDTO,
    WxLoginRequest,
    WxLoginResponse,
)
from softexam_server.security import create_access_token, derive_user_id, exchange_wx_code

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

_EBBINGHAUS_DAYS = (1, 2, 4, 7, 15)


def _compute_next_review(now: datetime, streak: int, is_mastered: bool) -> datetime | None:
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


@router.post("/wx-login", response_model=WxLoginResponse)
def wx_login(
    req: WxLoginRequest,
    db: Session = Depends(get_db),
    settings: ServerSettings = Depends(get_app_settings),
) -> WxLoginResponse:
    try:
        openid = exchange_wx_code(req.code, settings)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to exchange wx.login code: {exc}",
        ) from exc

    now = datetime.now(timezone.utc)
    user = db.scalar(select(User).where(User.openid == openid))
    if user is None:
        user = User(
            id=derive_user_id(openid),
            openid=openid,
            nickname=req.nickname or "软考备考者",
            exam_target_date=req.exam_target_date,
            study_mode=req.study_mode or "normal",
            weak_chapter_profile={},
        )
        db.add(user)
        db.flush()
    else:
        if req.nickname:
            user.nickname = req.nickname
        if req.exam_target_date is not None:
            user.exam_target_date = req.exam_target_date
        if req.study_mode is not None:
            user.study_mode = req.study_mode

    summary = GuestMergeSummary()
    has_guest_payload = bool(req.guest_progress or req.guest_daily_activity)

    # Idempotency guard when client retries guest merge with merge_id
    skip_merge = False
    if has_guest_payload and req.merge_id:
        existing_merge = db.get(SyncEvent, req.merge_id)
        if existing_merge is not None:
            skip_merge = True
            summary.skipped_duplicate_merge = True
        else:
            db.add(
                SyncEvent(
                    client_event_id=req.merge_id,
                    user_id=user.id,
                    event_type="guest_merge",
                    payload={
                        "progress_items": len(req.guest_progress),
                        "activity_items": len(req.guest_daily_activity),
                    },
                    occurred_at=now,
                )
            )

    if has_guest_payload and not skip_merge:
        # Validate referenced question_uids in bulk so unknown guest UIDs don't break FK
        requested_uids = {item.question_uid for item in req.guest_progress}
        known_uids: set[str] = set()
        if requested_uids:
            known_uids = set(
                db.scalars(select(Question.uid).where(Question.uid.in_(requested_uids))).all()
            )

        for item in req.guest_progress:
            if item.question_uid not in known_uids:
                summary.progress_skipped_unknown += 1
                continue

            item_ts = _ensure_aware(item.updated_at, now)
            existing = db.get(UserQuestionProgress, (user.id, item.question_uid))
            if existing is None:
                is_mastered = item.is_mastered or item.correct_streak >= 3
                db.add(
                    UserQuestionProgress(
                        user_id=user.id,
                        question_uid=item.question_uid,
                        wrong_count=item.wrong_count,
                        correct_streak=item.correct_streak,
                        next_review_at=_compute_next_review(now, item.correct_streak, is_mastered),
                        is_flagged=item.is_flagged,
                        is_mastered=is_mastered,
                        last_answer=item.last_answer,
                        last_is_correct=item.last_is_correct,
                        updated_at=item_ts,
                    )
                )
                db.flush()
            else:
                # Safe atomic merge: accumulate wrong counts, keep stronger mastery/flag, newer answer
                existing.wrong_count = existing.wrong_count + item.wrong_count
                existing.correct_streak = max(existing.correct_streak, item.correct_streak)
                existing.is_flagged = existing.is_flagged or item.is_flagged
                existing.is_mastered = (
                    existing.is_mastered or item.is_mastered or existing.correct_streak >= 3
                )
                existing_ts = _ensure_aware(existing.updated_at, now)
                if item.last_answer is not None and item_ts >= existing_ts:
                    existing.last_answer = item.last_answer
                    existing.last_is_correct = item.last_is_correct
                    existing.updated_at = item_ts
                existing.next_review_at = _compute_next_review(
                    now, existing.correct_streak, existing.is_mastered
                )
            summary.progress_merged += 1

        for act in req.guest_daily_activity:
            existing_act = db.get(UserDailyActivity, (user.id, act.study_date))
            if existing_act is None:
                db.add(
                    UserDailyActivity(
                        user_id=user.id,
                        study_date=act.study_date,
                        solved_count=act.solved_count,
                        correct_count=min(act.correct_count, act.solved_count),
                        mock_score=act.mock_score,
                        top_chapter_id=act.top_chapter_id,
                    )
                )
                db.flush()
            else:
                existing_act.solved_count += act.solved_count
                existing_act.correct_count = min(
                    existing_act.solved_count,
                    existing_act.correct_count + act.correct_count,
                )
                if act.mock_score is not None:
                    existing_act.mock_score = (
                        act.mock_score
                        if existing_act.mock_score is None
                        else max(existing_act.mock_score, act.mock_score)
                    )
                if act.top_chapter_id is not None:
                    existing_act.top_chapter_id = act.top_chapter_id
            summary.activity_merged += 1

    db.commit()
    db.refresh(user)

    token, expires_in = create_access_token(
        user_id=user.id,
        openid=user.openid,
        secret=settings.jwt_secret,
        expire_hours=settings.jwt_expire_hours,
    )
    return WxLoginResponse(
        access_token=token,
        expires_in=expires_in,
        user=UserProfileDTO(
            id=user.id,
            openid=user.openid,
            nickname=user.nickname,
            exam_target_date=user.exam_target_date,
            study_mode=user.study_mode,
            weak_chapter_profile=user.weak_chapter_profile or {},
        ),
        merged_summary=summary,
    )
