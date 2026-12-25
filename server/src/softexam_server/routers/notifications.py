"""User in-app notifications router (errata resolved thank-you & hot-update notices)."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from softexam_server.deps import get_current_user, get_db
from softexam_server.models import User, UserNotification
from softexam_server.schemas import UserNotificationDTO, UserNotificationsResponse

router = APIRouter(prefix="/api/v1/notifications", tags=["notifications"])


def _to_dto(n: UserNotification) -> UserNotificationDTO:
    return UserNotificationDTO(
        id=n.id,
        notif_type=n.notif_type,
        title=n.title,
        message=n.message,
        question_uid=n.question_uid,
        feedback_id=n.feedback_id,
        is_read=n.is_read,
        created_at=n.created_at,
        read_at=n.read_at,
    )


@router.get("", response_model=UserNotificationsResponse)
def list_notifications(
    unread_only: bool = Query(default=True),
    limit: int = Query(default=20, ge=1, le=50),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserNotificationsResponse:
    unread_count = int(
        db.scalar(
            select(func.count(UserNotification.id)).where(
                UserNotification.user_id == user.id,
                UserNotification.is_read.is_(False),
            )
        )
        or 0
    )

    stmt = select(UserNotification).where(UserNotification.user_id == user.id)
    if unread_only:
        stmt = stmt.where(UserNotification.is_read.is_(False))
    rows = db.scalars(
        stmt.order_by(desc(UserNotification.created_at), desc(UserNotification.id)).limit(limit)
    ).all()

    return UserNotificationsResponse(
        unread_count=unread_count,
        items=[_to_dto(r) for r in rows],
    )


@router.post("/{notification_id}/read", response_model=UserNotificationDTO)
def mark_notification_read(
    notification_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserNotificationDTO:
    row = db.get(UserNotification, notification_id)
    if row is None or row.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Notification not found: {notification_id}",
        )
    if not row.is_read:
        row.is_read = True
        row.read_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(row)
    return _to_dto(row)
