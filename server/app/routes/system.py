"""Liveness and readiness probes."""

from fastapi import APIRouter, Response, status
from sqlalchemy import text

from app import __version__
from app.config import get_settings
from app.deps import DB
from app.schemas import HealthOut, ReadyOut
from app.services import cache

router = APIRouter(tags=["system"])


@router.get("/health")
async def health() -> HealthOut:
    """Liveness: the process is up. Never touches the DB (cheap, used by the host)."""
    return HealthOut(status="ok", version=__version__)


@router.get("/ready", responses={503: {"model": ReadyOut}})
async def ready(db: DB, response: Response) -> ReadyOut:
    """Readiness: dependencies answer. 503 when the DB (or configured Redis) is down."""
    checks: dict[str, str] = {}
    try:
        await db.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception:
        checks["database"] = "error"
    if get_settings().redis_url:
        checks["redis"] = "ok" if await cache.ping() else "error"
    healthy = all(v == "ok" for v in checks.values())
    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return ReadyOut(status="ok" if healthy else "degraded", checks=checks)
