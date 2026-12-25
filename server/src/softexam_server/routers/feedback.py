"""Question errata feedback report router."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from softexam_server.deps import get_db, get_optional_user
from softexam_server.models import FeedbackReport, Question, User
from softexam_server.schemas import FeedbackReportRequest, FeedbackReportResponse

router = APIRouter(prefix="/api/v1/feedback", tags=["feedback"])


@router.post("/report", response_model=FeedbackReportResponse, status_code=status.HTTP_201_CREATED)
def submit_feedback_report(
    req: FeedbackReportRequest,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> FeedbackReportResponse:
    if db.get(Question, req.question_uid) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Question not found: {req.question_uid}",
        )

    report = FeedbackReport(
        user_id=user.id if user is not None else None,
        question_uid=req.question_uid,
        report_type=req.report_type,
        detail=req.detail.strip(),
        suggested_answer=req.suggested_answer.strip() if req.suggested_answer else None,
        status="pending",
    )
    db.add(report)
    db.commit()
    db.refresh(report)

    return FeedbackReportResponse(
        id=report.id,
        question_uid=report.question_uid,
        report_type=report.report_type,
        status=report.status,
        created_at=report.created_at,
    )
