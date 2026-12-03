"""FastAPI dependencies: DB session, current user, admin check, pagination."""

import logging
import math
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import Depends, HTTPException, Query, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from limits import parse
from limits.aio.strategies import FixedWindowRateLimiter
from limits.storage import storage_from_string
from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db import session_scope
from app.models import User
from app.security import AuthError, decode_token

log = logging.getLogger(__name__)
_bearer = HTTPBearer(auto_error=False)


async def get_db() -> AsyncIterator[AsyncSession]:
    async for session in session_scope():
        yield session


DB = Annotated[AsyncSession, Depends(get_db)]

_UNAUTHORIZED = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Not authenticated",
    headers={"WWW-Authenticate": "Bearer"},
)


async def current_user(
    request: Request,
    db: DB,
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    """Validate the access token and load the user from the DB on every request, so a
    deactivated or deleted user loses access immediately (no waiting for token expiry)."""
    if creds is None or creds.scheme.lower() != "bearer":
        raise _UNAUTHORIZED
    try:
        claims = decode_token(creds.credentials, "access")
    except AuthError:
        raise _UNAUTHORIZED from None
    user = await db.get(User, claims.sub)
    if user is None or not user.is_active:
        raise _UNAUTHORIZED
    request.state.user_id = str(user.id)  # used by the rate limiter and access log
    return user


CurrentUser = Annotated[User, Depends(current_user)]


async def require_admin(user: CurrentUser) -> User:
    if user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin only")
    return user


AdminUser = Annotated[User, Depends(require_admin)]


async def not_demo(user: CurrentUser) -> None:
    """Everyone shares the demo account, so nobody may put their resume in it or delete its data."""
    if user.is_demo:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "The shared demo uses a sample resume and job. Sign up to use your own.",
        )


# --- rate limiting -----------------------------------------------------------------------
# Built on `limits` (the engine under slowapi), see docs/decisions.md D7. Storage is Redis
# when REDIS_URL is set (shared by all API instances), else in-process memory.

_limiter: FixedWindowRateLimiter | None = None


def _get_limiter() -> FixedWindowRateLimiter:
    global _limiter
    if _limiter is None:
        url = get_settings().redis_url
        uri = f"async+{url}" if url else "async+memory://"
        _limiter = FixedWindowRateLimiter(storage_from_string(uri))
    return _limiter


def reset_rate_limits() -> None:
    """Tests only: start from empty counters."""
    global _limiter
    _limiter = None


async def enforce_rate_limit(limit: str, key: str) -> None:
    """Count one hit for `key`; raise 429 with Retry-After when over `limit` ("5/minute")."""
    if not get_settings().rate_limit_enabled:
        return
    item = parse(limit)
    limiter = _get_limiter()
    try:
        allowed = await limiter.hit(item, key)
    except Exception:  # storage down: fail open rather than lock everyone out
        log.warning("rate limit storage unavailable")
        return
    if not allowed:
        stats = await limiter.get_window_stats(item, key)
        retry_after = max(1, math.ceil(stats.reset_time - time.time()))
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests. Please slow down and try again shortly.",
            headers={"Retry-After": str(retry_after)},
        )


def client_ip(request: Request) -> str:
    # Behind Render's proxy, uvicorn --proxy-headers puts the real client IP here.
    return request.client.host if request.client else "unknown"


def limit_by_ip(name: str, setting: str) -> Callable[[Request], Awaitable[None]]:
    """Dependency factory: `Depends(limit_by_ip("login", "rate_limit_login_ip"))`."""

    async def dependency(request: Request) -> None:
        limit = str(getattr(get_settings(), setting))
        await enforce_rate_limit(limit, f"{name}:ip:{client_ip(request)}")

    return dependency


def limit_by_user(name: str, setting: str) -> Callable[[User], Awaitable[None]]:
    async def dependency(user: CurrentUser) -> None:
        limit = str(getattr(get_settings(), setting))
        await enforce_rate_limit(limit, f"{name}:user:{user.id}")

    return dependency


# --- pagination --------------------------------------------------------------------------


@dataclass(frozen=True)
class Pagination:
    limit: int
    offset: int


def pagination(
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Pagination:
    return Pagination(limit=limit, offset=offset)


PageParams = Annotated[Pagination, Depends(pagination)]


async def paginate[M](db: AsyncSession, stmt: Select[M], page: Pagination) -> tuple[list[M], int]:
    """Run `stmt` with LIMIT/OFFSET and also return the total row count."""
    total = await db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
    rows = await db.scalars(stmt.limit(page.limit).offset(page.offset))
    return list(rows), int(total or 0)


async def get_owned[M](db: AsyncSession, model: type[M], item_id: uuid.UUID, user: User) -> M:
    """Load a row owned by `user`, or 404. Another user's id also gives 404 (not 403), so
    the API never reveals that someone else's item exists."""
    table: Any = model
    row = await db.scalar(select(table).where(table.id == item_id, table.user_id == user.id))
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    return row  # type: ignore[no-any-return]
