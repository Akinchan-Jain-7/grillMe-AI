"""Authorization matrix: every route x {anonymous, other user, owner, admin}.

`ROUTES` must list every route in the app (a test enforces this), so adding an endpoint
without deciding who may call it fails CI. Later phases add owner-scoped routes such as
`/resumes/{id}`, where "other user" must get 404 (not 403: don't reveal existence).
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.main import API_PREFIX, app
from tests.conftest import PASSWORD, bearer, make_admin, register

Role = str  # "anonymous" | "other" | "owner" | "admin"


@dataclass
class Case:
    method: str
    path: str
    expected: dict[Role, int]
    body: Callable[[dict[str, Any]], Any] | None = None
    tags: set[str] = field(default_factory=set)


PUBLIC = {"anonymous": 200, "other": 200, "owner": 200, "admin": 200}
SELF = {"anonymous": 401, "other": 200, "owner": 200, "admin": 200}

ROUTES: list[Case] = [
    Case("GET", "/health", PUBLIC),
    Case("GET", "/ready", PUBLIC),
    # auth endpoints are public by design; their own tests cover behaviour
    Case("POST", "/auth/register", {}, tags={"public-auth"}),
    Case("POST", "/auth/login", {}, tags={"public-auth"}),
    Case("POST", "/auth/refresh", {}, tags={"public-auth"}),
    Case("POST", "/auth/logout", {}, tags={"public-auth"}),
    Case("POST", "/auth/forgot-password", {}, tags={"public-auth"}),
    Case("POST", "/auth/reset-password", {}, tags={"public-auth"}),
    # "/users/me" routes act on the caller, so other users simply act on themselves
    Case("GET", "/users/me", SELF),
    Case("PATCH", "/users/me", SELF, body=lambda _: {"full_name": "New Name"}),
    Case(
        "POST",
        "/users/me/password",
        {"anonymous": 401, "other": 204, "owner": 204, "admin": 204},
        body=lambda _: {"current_password": PASSWORD, "new_password": PASSWORD},
    ),
    Case("GET", "/users/me/export", SELF),
    Case("DELETE", "/users/me", {"anonymous": 401, "other": 204, "owner": 204, "admin": 204}),
]


async def test_matrix_covers_every_route() -> None:
    declared = {(c.method, c.path) for c in ROUTES}
    actual = {
        (method.upper(), path.removeprefix(API_PREFIX))
        for path, operations in app.openapi()["paths"].items()
        for method in operations
    }
    assert actual == declared


Caller = Callable[[Case], Awaitable[httpx.Response]]


@pytest.fixture
async def callers(client: httpx.AsyncClient, db: AsyncSession) -> dict[Role, Caller]:
    owner = await register(client, "owner@example.com", "Owner")
    other = await register(client, "other@example.com", "Other")
    admin = await register(client, "admin@example.com", "Admin")
    await make_admin(db, "admin@example.com")
    ctx: dict[str, Any] = {}  # ids of owner's resources, filled by later phases

    def make(headers: dict[str, str]) -> Caller:
        async def call(case: Case) -> httpx.Response:
            body = case.body(ctx) if case.body else None
            return await client.request(
                case.method, case.path.format(**ctx), headers=headers, json=body
            )

        return call

    return {
        "anonymous": make({}),
        "other": make(bearer(other)),
        "owner": make(bearer(owner)),
        "admin": make(bearer(admin)),
    }


@pytest.mark.parametrize(
    "case",
    [c for c in ROUTES if "public-auth" not in c.tags],
    ids=lambda c: f"{c.method} {c.path}",
)
@pytest.mark.parametrize("role", ["anonymous", "other", "owner", "admin"])
async def test_access_matrix(case: Case, role: Role, callers: dict[Role, Caller]) -> None:
    response = await callers[role](case)
    assert response.status_code == case.expected[role], response.text
