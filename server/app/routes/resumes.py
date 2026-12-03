"""Resumes: upload (PDF/DOCX), list, get, delete. Only the owner can see a resume."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, UploadFile, status
from sqlalchemy import select

from app.config import get_settings
from app.deps import DB, CurrentUser, PageParams, get_owned, not_demo, paginate
from app.models import Resume
from app.schemas import Page, ResumeDetail, ResumeOut
from app.services import matcher, parser

router = APIRouter(prefix="/resumes", tags=["resumes"])


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(not_demo)])
async def upload_resume(file: UploadFile, user: CurrentUser, db: DB) -> ResumeDetail:
    max_bytes = get_settings().max_resume_mb * 1024 * 1024
    data = await file.read(max_bytes + 1)  # never read more than the limit + 1 byte
    try:
        resume = await parser.create_resume(db, user.id, file.filename or "resume", data)
    except parser.UploadError as exc:
        raise HTTPException(exc.status, str(exc)) from None
    return ResumeDetail.model_validate(resume)


@router.get("")
async def list_resumes(user: CurrentUser, db: DB, page: PageParams) -> Page[ResumeOut]:
    stmt = select(Resume).where(Resume.user_id == user.id).order_by(Resume.created_at.desc())
    rows, total = await paginate(db, stmt, page)
    items = [ResumeOut.model_validate(r) for r in rows]
    return Page(items=items, total=total, limit=page.limit, offset=page.offset)


@router.get("/{resume_id}")
async def get_resume(resume_id: uuid.UUID, user: CurrentUser, db: DB) -> ResumeDetail:
    return ResumeDetail.model_validate(await get_owned(db, Resume, resume_id, user))


@router.delete(
    "/{resume_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(not_demo)],
)
async def delete_resume(resume_id: uuid.UUID, user: CurrentUser, db: DB) -> None:
    resume = await get_owned(db, Resume, resume_id, user)
    await matcher.forget_matches(db, resume_id=resume.id)
    await db.delete(resume)
    await db.commit()
