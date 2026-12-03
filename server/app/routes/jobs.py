"""Job descriptions: create from pasted text, list, get, delete (owner only)."""

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy import select

from app.deps import DB, CurrentUser, PageParams, get_owned, not_demo, paginate
from app.models import JobDescription
from app.schemas import JobDetail, JobIn, JobOut, Page
from app.services import matcher, parser

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(not_demo)])
async def create_job(body: JobIn, user: CurrentUser, db: DB) -> JobDetail:
    job = await parser.create_job(db, user.id, body.text, body.title, body.company)
    return JobDetail.model_validate(job)


@router.get("")
async def list_jobs(user: CurrentUser, db: DB, page: PageParams) -> Page[JobOut]:
    stmt = (
        select(JobDescription)
        .where(JobDescription.user_id == user.id)
        .order_by(JobDescription.created_at.desc())
    )
    rows, total = await paginate(db, stmt, page)
    items = [JobOut.model_validate(r) for r in rows]
    return Page(items=items, total=total, limit=page.limit, offset=page.offset)


@router.get("/{job_id}")
async def get_job(job_id: uuid.UUID, user: CurrentUser, db: DB) -> JobDetail:
    return JobDetail.model_validate(await get_owned(db, JobDescription, job_id, user))


@router.delete(
    "/{job_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(not_demo)],
)
async def delete_job(job_id: uuid.UUID, user: CurrentUser, db: DB) -> None:
    job = await get_owned(db, JobDescription, job_id, user)
    await matcher.forget_matches(db, jd_id=job.id)
    await db.delete(job)
    await db.commit()
