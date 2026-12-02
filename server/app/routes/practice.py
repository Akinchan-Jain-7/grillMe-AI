"""Daily practice: 5 questions from due/weak topics (spaced repetition)."""

import uuid

from fastapi import APIRouter, Depends, HTTPException

from app.deps import DB, CurrentUser, limit_by_user
from app.schemas import PracticeAnswerIn, PracticeAttemptOut, PracticeItem, PracticeToday
from app.services import practice

router = APIRouter(prefix="/practice", tags=["practice"])


@router.get("/today")
async def get_today(user: CurrentUser, db: DB) -> PracticeToday:
    items = await practice.today(db, user.id)
    return PracticeToday(
        date=practice.today_ist().isoformat(),
        items=[PracticeItem.model_validate(i) for i in items],
    )


@router.post(
    "/{question_id}/answer",
    dependencies=[Depends(limit_by_user("answer", "rate_limit_answer"))],
)
async def answer(
    question_id: uuid.UUID, body: PracticeAnswerIn, user: CurrentUser, db: DB
) -> PracticeAttemptOut:
    """Only questions in today's set can be answered, once each (409 the second time)."""
    try:
        attempt = await practice.answer(db, user.id, question_id, body.text)
    except practice.PracticeError as exc:
        raise HTTPException(exc.status, str(exc)) from None
    return PracticeAttemptOut.model_validate(practice.attempt_view(attempt))
