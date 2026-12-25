"""Daily 20:00 Ebbinghaus WeChat subscription message gentle recall job.

Rules (backend-rag-architecture.md §7.2):
- Scans users with due Ebbinghaus reviews (`next_review_at <= now` & `is_mastered == False`)
  AND `subscribe_quotas.remaining_count > 0`.
- Strict throttling: at most 1 push per user per calendar day (Asia/Shanghai UTC+8),
  enforced via `subscribe_quotas.last_sent_at`.
- Defaults to `--dry-run` (safe rehearsal without calling WeChat API or decrementing quotas).
- `--live` sends real WeChat subscribe messages via `message/subscribe/send` and decrements quota.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from softexam_server.config import ServerSettings
from softexam_server.models import SubscribeQuota, User, UserQuestionProgress

CST_TZ = timezone(timedelta(hours=8))


@dataclass
class ReminderCandidate:
    user_id: str
    openid: str
    template_id: str
    remaining_count: int
    due_review_count: int
    days_left: int | None
    payload: dict[str, Any]
    status: str = "dry_run"  # dry_run | sent | skipped_already_sent_today | failed
    error: str | None = None


@dataclass
class ReminderRunReport:
    mode: str  # "dry_run" | "live"
    run_at: str
    local_date: str
    scanned_users: int = 0
    eligible_count: int = 0
    sent_count: int = 0
    skipped_daily_cap_count: int = 0
    failed_count: int = 0
    candidates: list[ReminderCandidate] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "run_at": self.run_at,
            "local_date": self.local_date,
            "scanned_users": self.scanned_users,
            "eligible_count": self.eligible_count,
            "sent_count": self.sent_count,
            "skipped_daily_cap_count": self.skipped_daily_cap_count,
            "failed_count": self.failed_count,
            "candidates": [
                {
                    "user_id": c.user_id,
                    "openid": c.openid,
                    "template_id": c.template_id,
                    "remaining_count": c.remaining_count,
                    "due_review_count": c.due_review_count,
                    "days_left": c.days_left,
                    "status": c.status,
                    "error": c.error,
                    "payload": c.payload,
                }
                for c in self.candidates
            ],
        }


def _to_cst_date(dt: datetime) -> date:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(CST_TZ).date()


def _build_wx_subscribe_payload(
    *,
    openid: str,
    template_id: str,
    due_count: int,
    days_left: int | None,
    miniprogram_state: str = "formal",
) -> dict[str, Any]:
    countdown_text = f"距软考还有{days_left}天" if days_left is not None else "稳步冲刺45分"
    return {
        "touser": openid,
        "template_id": template_id,
        "page": "pages/quiz/index?mode=ebbinghaus",
        "miniprogram_state": miniprogram_state,
        "lang": "zh_CN",
        "data": {
            "thing1": {"value": f"今日有{due_count}道错题到期巩固"},
            "thing2": {"value": countdown_text[:20]},
            "thing3": {"value": "点击直达5分钟艾宾浩斯巩固"},
        },
    }


def _fetch_wx_access_token(settings: ServerSettings) -> str:
    if not settings.wx_appid or not settings.wx_secret:
        raise RuntimeError(
            "WX_APPID and WX_SECRET must be configured before running send-reminders --live"
        )
    resp = httpx.get(
        "https://api.weixin.qq.com/cgi-bin/token",
        params={
            "grant_type": "client_credential",
            "appid": settings.wx_appid,
            "secret": settings.wx_secret,
        },
        timeout=10.0,
    )
    resp.raise_for_status()
    body = resp.json()
    token = body.get("access_token")
    if not token:
        raise RuntimeError(
            f"WeChat token request failed ({body.get('errcode')}): {body.get('errmsg')}"
        )
    return str(token)


def _send_wx_subscribe_message(access_token: str, payload: dict[str, Any]) -> None:
    resp = httpx.post(
        "https://api.weixin.qq.com/cgi-bin/message/subscribe/send",
        params={"access_token": access_token},
        json=payload,
        timeout=10.0,
    )
    resp.raise_for_status()
    body = resp.json()
    if int(body.get("errcode", 0)) != 0:
        raise RuntimeError(
            f"WeChat subscribe/send failed ({body.get('errcode')}): {body.get('errmsg')}"
        )


def run_ebbinghaus_reminders(
    session: Session,
    settings: ServerSettings,
    *,
    live: bool = False,
    now: datetime | None = None,
    template_id_override: str | None = None,
    sender_fn: Callable[[dict[str, Any]], None] | None = None,
) -> ReminderRunReport:
    """Scan due Ebbinghaus reviews and send (or dry-run) daily WeChat subscription reminders."""
    run_now = now or datetime.now(timezone.utc)
    if run_now.tzinfo is None:
        run_now = run_now.replace(tzinfo=timezone.utc)
    today_cst = _to_cst_date(run_now)

    report = ReminderRunReport(
        mode="live" if live else "dry_run",
        run_at=run_now.isoformat(),
        local_date=today_cst.isoformat(),
    )

    # 1. Aggregate due (unmastered & next_review_at <= now) counts per user
    due_rows = session.execute(
        select(
            UserQuestionProgress.user_id,
            func.count(UserQuestionProgress.question_uid).label("due_cnt"),
        )
        .where(
            UserQuestionProgress.is_mastered.is_(False),
            UserQuestionProgress.next_review_at.is_not(None),
            UserQuestionProgress.next_review_at <= run_now,
        )
        .group_by(UserQuestionProgress.user_id)
    ).all()

    due_by_user: dict[str, int] = {str(uid): int(cnt) for uid, cnt in due_rows if int(cnt) > 0}
    report.scanned_users = len(due_by_user)
    if not due_by_user:
        return report

    target_template = (template_id_override or settings.wx_subscribe_template_id or "").strip()

    # Load all quotas & users for due users
    quotas = session.scalars(
        select(SubscribeQuota).where(SubscribeQuota.user_id.in_(list(due_by_user.keys())))
    ).all()
    quotas_by_user: dict[str, list[SubscribeQuota]] = {}
    for q in quotas:
        quotas_by_user.setdefault(q.user_id, []).append(q)

    users_map = {
        u.id: u
        for u in session.scalars(select(User).where(User.id.in_(list(due_by_user.keys())))).all()
    }

    access_token: str | None = None
    if live and sender_fn is None:
        if not target_template and not any(
            q.remaining_count > 0 for qs in quotas_by_user.values() for q in qs
        ):
            return report
        access_token = _fetch_wx_access_token(settings)

    for user_id, due_count in sorted(due_by_user.items()):
        user = users_map.get(user_id)
        user_quotas = quotas_by_user.get(user_id, [])
        if user is None or not user_quotas:
            continue

        # Enforce strict max 1 push per user per calendar day across all templates
        already_sent_today = any(
            q.last_sent_at is not None and _to_cst_date(q.last_sent_at) == today_cst
            for q in user_quotas
        )

        # Pick eligible quota row with remaining_count > 0
        eligible_quotas = [
            q
            for q in user_quotas
            if q.remaining_count > 0 and (not target_template or q.template_id == target_template)
        ]
        if not eligible_quotas:
            continue

        chosen_quota = sorted(
            eligible_quotas, key=lambda q: (-q.remaining_count, q.template_id)
        )[0]

        days_left: int | None = None
        if user.exam_target_date is not None:
            days_left = max(0, (user.exam_target_date - today_cst).days)

        payload = _build_wx_subscribe_payload(
            openid=user.openid,
            template_id=chosen_quota.template_id,
            due_count=due_count,
            days_left=days_left,
            miniprogram_state=settings.wx_miniprogram_state,
        )

        candidate = ReminderCandidate(
            user_id=user.id,
            openid=user.openid,
            template_id=chosen_quota.template_id,
            remaining_count=chosen_quota.remaining_count,
            due_review_count=due_count,
            days_left=days_left,
            payload=payload,
        )

        if already_sent_today:
            candidate.status = "skipped_already_sent_today"
            report.skipped_daily_cap_count += 1
            report.candidates.append(candidate)
            continue

        report.eligible_count += 1
        if not live:
            candidate.status = "dry_run"
            report.candidates.append(candidate)
            continue

        try:
            if sender_fn is not None:
                sender_fn(payload)
            else:
                assert access_token is not None
                _send_wx_subscribe_message(access_token, payload)
            chosen_quota.remaining_count = max(0, chosen_quota.remaining_count - 1)
            chosen_quota.last_sent_at = run_now
            chosen_quota.updated_at = run_now
            candidate.remaining_count = chosen_quota.remaining_count
            candidate.status = "sent"
            report.sent_count += 1
        except Exception as exc:
            candidate.status = "failed"
            candidate.error = str(exc)
            report.failed_count += 1

        report.candidates.append(candidate)

    if live:
        session.commit()

    return report
