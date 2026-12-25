"""WeChat one-time subscription message authorization quota router."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from softexam_server.deps import get_current_user, get_db
from softexam_server.models import SubscribeQuota, User
from softexam_server.schemas import NotifySubscribeRequest, NotifySubscribeResponse

router = APIRouter(prefix="/api/v1/notify", tags=["notify"])


@router.post("/subscribe", response_model=NotifySubscribeResponse)
def record_subscribe_quota(
    req: NotifySubscribeRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotifySubscribeResponse:
    now = datetime.now(timezone.utc)
    quota = db.get(SubscribeQuota, (user.id, req.template_id))
    if quota is None:
        quota = SubscribeQuota(
            user_id=user.id,
            template_id=req.template_id,
            remaining_count=req.count_delta,
            last_authorized_at=now,
            updated_at=now,
        )
        db.add(quota)
    else:
        quota.remaining_count += req.count_delta
        quota.last_authorized_at = now
        quota.updated_at = now

    db.commit()
    db.refresh(quota)

    return NotifySubscribeResponse(
        template_id=quota.template_id,
        remaining_count=quota.remaining_count,
        last_authorized_at=quota.last_authorized_at,
    )
