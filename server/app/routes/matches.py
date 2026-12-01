"""Match a resume against a job description: score + skill gaps (cached per pair)."""

import uuid

from fastapi import APIRouter

from app.deps import DB, CurrentUser, get_owned
from app.models import JobDescription, Match, Resume
from app.schemas import MatchIn, MatchOut
from app.services import matcher

router = APIRouter(prefix="/matches", tags=["matches"])


@router.post("")
async def create_match(body: MatchIn, user: CurrentUser, db: DB) -> MatchOut:
    """Idempotent: the same pair returns the same stored match."""
    resume = await get_owned(db, Resume, body.resume_id, user)
    jd = await get_owned(db, JobDescription, body.jd_id, user)
    return MatchOut.model_validate(await matcher.get_or_create_match(db, user.id, resume, jd))


@router.get("/{match_id}")
async def get_match(match_id: uuid.UUID, user: CurrentUser, db: DB) -> MatchOut:
    match = await get_owned(db, Match, match_id, user)
    return MatchOut.model_validate(matcher.match_to_dict(match))
