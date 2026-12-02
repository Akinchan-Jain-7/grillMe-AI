"""The current user's own account: profile, password, export, delete."""

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import delete, select

from app.deps import DB, CurrentUser
from app.models import (
    InterviewSession,
    JobDescription,
    Match,
    PracticeAttempt,
    Resume,
    TopicMastery,
    Turn,
    User,
)
from app.schemas import ChangePasswordIn, ExportOut, UserOut, UserUpdateIn
from app.security import hash_password, revoke_all_refresh_tokens, verify_password

router = APIRouter(prefix="/users", tags=["users"])

_DEMO_READ_ONLY = HTTPException(
    status.HTTP_403_FORBIDDEN, "The demo account can't change its profile, password or be deleted"
)


@router.get("/me")
async def get_me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)


@router.patch("/me")
async def update_me(body: UserUpdateIn, user: CurrentUser, db: DB) -> UserOut:
    if user.is_demo:
        raise _DEMO_READ_ONLY
    user.full_name = body.full_name
    await db.commit()
    return UserOut.model_validate(user)


@router.post("/me/password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(body: ChangePasswordIn, user: CurrentUser, db: DB) -> None:
    if user.is_demo:
        raise _DEMO_READ_ONLY
    if not verify_password(user.password_hash, body.current_password):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is incorrect")
    user.password_hash = hash_password(body.new_password)
    await revoke_all_refresh_tokens(db, user.id)  # other devices must log in again
    await db.commit()


def _row_to_dict(row: Any, exclude: tuple[str, ...] = ()) -> dict[str, Any]:
    return {
        c.key: getattr(row, c.key)
        for c in row.__table__.columns
        if c.key not in exclude and c.key not in ("embedding", "tsv")
    }


@router.get("/me/export")
async def export_me(user: CurrentUser, db: DB) -> ExportOut:
    """Everything stored about the user, as JSON (GDPR-style data portability)."""
    data: dict[str, list[dict[str, Any]]] = {}
    for name, model in (
        ("resumes", Resume),
        ("job_descriptions", JobDescription),
        ("matches", Match),
        ("interview_sessions", InterviewSession),
        ("topic_mastery", TopicMastery),
        ("practice_attempts", PracticeAttempt),
    ):
        rows = await db.scalars(select(model).where(model.user_id == user.id))
        data[name] = [_row_to_dict(r) for r in rows]
    turns = await db.scalars(
        select(Turn)
        .join(InterviewSession, Turn.session_id == InterviewSession.id)
        .where(InterviewSession.user_id == user.id)
        .order_by(Turn.session_id, Turn.index)
    )
    data["turns"] = [_row_to_dict(t) for t in turns]
    return ExportOut(exported_at=datetime.now(UTC), user=UserOut.model_validate(user), data=data)


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
async def delete_me(user: CurrentUser, db: DB) -> None:
    """Deletes the account; ON DELETE CASCADE removes all of the user's data."""
    if user.is_demo:
        raise _DEMO_READ_ONLY
    await db.execute(delete(User).where(User.id == user.id))
    await db.commit()
