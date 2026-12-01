"""Test setup: a real Postgres + pgvector database (`grillme_test`), fake AI provider,
in-memory cache, and every table emptied after each test.

All tests are `async def` (even ones that don't await) because the autouse cleanup fixture
is async and runs on the test's event loop."""

import asyncio
import os
import subprocess
import sys
from collections.abc import AsyncIterator, Iterator
from typing import Any

import psycopg
import pytest

TEST_DB_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://grillme:grillme@127.0.0.1:5433/grillme_test"
)
os.environ.update(
    APP_ENV="test",
    DATABASE_URL=TEST_DB_URL,
    LLM_PROVIDER="fake",
    REDIS_URL="",
    RATE_LIMIT_ENABLED="false",
    JWT_SECRET="test-secret-that-is-long-enough-for-hs256-0123456789",
)

import httpx  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.db import get_sessionmaker  # noqa: E402
from app.deps import reset_rate_limits  # noqa: E402
from app.main import app  # noqa: E402
from app.services import cache  # noqa: E402


def pytest_asyncio_loop_factories(config: Any, item: Any) -> dict[str, Any]:
    """Use a selector event loop everywhere. It's the default on Linux, and psycopg's async
    mode can't use Windows' default Proactor loop."""
    return {"selector": asyncio.SelectorEventLoop}


def _create_test_database() -> None:
    sync_url = TEST_DB_URL.replace("postgresql+psycopg://", "postgresql://")
    admin_url, db_name = sync_url.rsplit("/", 1)
    with psycopg.connect(f"{admin_url}/postgres", autocommit=True) as conn:
        exists = conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (db_name,)).fetchone()
        if not exists:
            conn.execute(f'CREATE DATABASE "{db_name}"')


@pytest.fixture(scope="session", autouse=True)
def _migrated_database() -> None:
    """Create the test DB and run the real migrations once per test run."""
    _create_test_database()
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        check=True,
        env={**os.environ, "DATABASE_URL": TEST_DB_URL},
        capture_output=True,
    )


@pytest.fixture(autouse=True)
async def _clean_state() -> AsyncIterator[None]:
    cache.clear_memory()
    reset_rate_limits()
    yield
    async with get_sessionmaker()() as session:
        tables = await session.scalars(
            text(
                "SELECT tablename FROM pg_tables WHERE schemaname='public' "
                "AND tablename <> 'alembic_version'"
            )
        )
        await session.execute(text(f"TRUNCATE {', '.join(tables)} CASCADE"))
        await session.commit()


@pytest.fixture
def settings() -> Iterator[Any]:
    """The live settings object; attributes changed via monkeypatch are restored."""
    yield get_settings()


@pytest.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test/api/v1") as c:
        yield c


@pytest.fixture
async def db() -> AsyncIterator[AsyncSession]:
    async with get_sessionmaker()() as session:
        yield session


# --- helpers ---------------------------------------------------------------------------

PASSWORD = "correct-horse-battery"


async def register(
    client: httpx.AsyncClient, email: str = "alice@example.com", name: str = "Alice"
) -> dict[str, str]:
    r = await client.post(
        "/auth/register", json={"email": email, "full_name": name, "password": PASSWORD}
    )
    assert r.status_code == 201, r.text
    return dict(r.json())


def bearer(tokens: dict[str, str]) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


async def make_admin(db: AsyncSession, email: str) -> None:
    await db.execute(text("UPDATE users SET role='admin' WHERE email=:e"), {"e": email})
    await db.commit()
