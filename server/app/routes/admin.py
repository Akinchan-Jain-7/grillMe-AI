"""Admin only: AI usage and cost stats, and re-ingesting the knowledge base."""

from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Query

from app.deps import DB, AdminUser
from app.schemas import IngestOut, UsageOut
from app.services import reports
from scripts.ingest import ingest

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/usage")
async def get_usage(
    _: AdminUser, db: DB, days: Annotated[int, Query(ge=1, le=90)] = 14
) -> UsageOut:
    return UsageOut.model_validate(await reports.usage(db, days))


@router.post("/reingest")
async def reingest(_: AdminUser, db: DB) -> IngestOut:
    """Re-read knowledge/ and embed only what changed. Bumps kb_version, which also
    invalidates every cached retrieval result."""
    return IngestOut(**asdict(await ingest(db)))
