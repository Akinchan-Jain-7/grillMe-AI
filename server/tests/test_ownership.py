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
from tests.samples import JD_TEXT, make_pdf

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
CREATE = {"anonymous": 401, "other": 201, "owner": 201, "admin": 201}
OWNER_ONLY = {"anonymous": 401, "other": 404, "owner": 200, "admin": 404}
ADMIN_ONLY = {"anonymous": 401, "other": 403, "owner": 403, "admin": 200}
WEBM = b"\x1aE\xdf\xa3" + b"\x00" * 200  # starts with the WebM (EBML) magic bytes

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
    Case("POST", "/auth/demo", {}, tags={"public-auth"}),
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
    # creating and listing: everyone signed in works on their own data
    Case("POST", "/resumes", CREATE, tags={"upload"}),
    Case("GET", "/resumes", SELF),
    Case("POST", "/jobs", CREATE, body=lambda _: {"text": JD_TEXT}),
    Case("GET", "/jobs", SELF),
    # someone else's resource is 404 for everyone but its owner (admins included)
    Case("GET", "/resumes/{resume_id}", OWNER_ONLY),
    Case("DELETE", "/resumes/{resume_id}", {**OWNER_ONLY, "owner": 204}),
    Case("GET", "/jobs/{job_id}", OWNER_ONLY),
    Case("DELETE", "/jobs/{job_id}", {**OWNER_ONLY, "owner": 204}),
    Case(
        "POST",
        "/matches",
        OWNER_ONLY,
        body=lambda c: {"resume_id": c["resume_id"], "jd_id": c["jd_id"]},
    ),
    Case("GET", "/matches/{match_id}", OWNER_ONLY),
    # interviews: the owner's interview has a question waiting for an answer
    Case("POST", "/interviews", CREATE, body=lambda _: {"type": "hr", "num_questions": 1}),
    Case("GET", "/interviews", SELF),
    Case("GET", "/interviews/presets", SELF),
    Case("GET", "/interviews/{interview_id}", OWNER_ONLY),
    Case("GET", "/interviews/{interview_id}/stream", OWNER_ONLY),
    Case("GET", "/interviews/{interview_id}/speech", {**OWNER_ONLY, "owner": 204}),  # fake voice
    Case("POST", "/interviews/{interview_id}/answer", OWNER_ONLY, body=lambda _: {"text": "hi"}),
    Case("POST", "/interviews/{interview_id}/skip", OWNER_ONLY),
    Case("POST", "/interviews/{interview_id}/hint", OWNER_ONLY),
    Case("POST", "/interviews/{interview_id}/finish", OWNER_ONLY),
    Case("POST", "/interviews/{interview_id}/share", {**OWNER_ONLY, "owner": 409}),  # not done
    # public by design (signed link); covered in test_interviews.py
    Case("GET", "/interviews/shared/{token}", {}, tags={"public-auth"}),
    Case("GET", "/interviews/{interview_id}/report", {**OWNER_ONLY, "owner": 409}),  # not done
    Case("POST", "/interviews/{interview_id}/answer-audio", OWNER_ONLY, tags={"audio"}),
    # practice and dashboard act on the caller's own data
    Case("GET", "/practice/today", SELF),
    # needs a question from the caller's own daily set: covered in test_practice_dashboard.py
    Case("POST", "/practice/{question_id}/answer", {}, tags={"public-auth"}),
    Case("GET", "/dashboard", SELF),
    # admin only (403, not 404: the route itself isn't secret)
    Case("GET", "/admin/usage", ADMIN_ONLY),
    Case("POST", "/admin/reingest", ADMIN_ONLY),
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
    # The owner's resources that the id-based routes point at.
    oh = bearer(owner)
    files = {"file": ("cv.pdf", make_pdf(), "application/pdf")}
    resume = (await client.post("/resumes", headers=oh, files=files)).json()
    job = (await client.post("/jobs", headers=oh, json={"text": JD_TEXT})).json()
    pair = {"resume_id": resume["id"], "jd_id": job["id"]}
    match = (await client.post("/matches", headers=oh, json=pair)).json()
    interview = (
        await client.post("/interviews", headers=oh, json={"type": "hr", "num_questions": 2})
    ).json()
    await client.get(f"/interviews/{interview['id']}/stream", headers=oh)  # ask question 1
    ctx: dict[str, Any] = {
        **pair,
        "job_id": job["id"],
        "match_id": match["id"],
        "interview_id": interview["id"],
    }

    def make(headers: dict[str, str]) -> Caller:
        async def call(case: Case) -> httpx.Response:
            if "audio" in case.tags:
                audio = {"file": ("a.webm", WEBM, "audio/webm")}
                return await client.post(case.path.format(**ctx), headers=headers, files=audio)
            if "upload" in case.tags:
                upload = {"file": ("cv.pdf", make_pdf(), "application/pdf")}
                return await client.post(case.path, headers=headers, files=upload)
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
