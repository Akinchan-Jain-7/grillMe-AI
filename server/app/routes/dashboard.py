"""The signed-in user's dashboard numbers."""

from fastapi import APIRouter

from app.deps import DB, CurrentUser
from app.schemas import DashboardOut, InterviewOut
from app.services import reports

router = APIRouter(tags=["dashboard"])


@router.get("/dashboard")
async def get_dashboard(user: CurrentUser, db: DB) -> DashboardOut:
    data = await reports.dashboard(db, user.id)
    data["recent"] = [InterviewOut.model_validate(s) for s in data["recent"]]
    return DashboardOut.model_validate(data)
