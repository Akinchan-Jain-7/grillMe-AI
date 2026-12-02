"""End-to-end interview flows through the API, with the fake AI provider."""

import asyncio
import uuid
from typing import Any

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Question, TopicMastery, Turn
from app.services import llm
from scripts.ingest import ingest
from tests.conftest import bearer, register
from tests.interview_helpers import answer, next_question, parse_sse
from tests.samples import JD_TEXT, make_pdf

SHALLOW = "I am not sure."


@pytest.fixture
async def kb(db: AsyncSession) -> None:
    await ingest(db)  # the real knowledge base, embedded with the free fake provider


async def good_answer(db: AsyncSession, question: dict[str, Any]) -> str:
    """An answer that covers the bank question's key points (fake evaluator rewards that)."""
    turn = await db.get(Turn, uuid.UUID(question["turn_id"]))
    assert turn is not None
    points: list[str] = []
    for qid in turn.source_ids:
        q = await db.get(Question, uuid.UUID(qid))
        points += list(q.key_points) if q else []
    filler = "because it matters in practice, with trade-offs and a concrete example " * 4
    return ". ".join(points or ["requirements alternatives tradeoff example"]) + ". " + filler


async def create(client: httpx.AsyncClient, h: dict[str, str], **body: Any) -> dict[str, Any]:
    r = await client.post("/interviews", headers=h, json=body)
    assert r.status_code == 201, r.text
    return dict(r.json())


async def test_full_preset_interview_end_to_end(
    client: httpx.AsyncClient, db: AsyncSession, kb: None
) -> None:
    h = bearer(await register(client))
    resume = (
        await client.post(
            "/resumes", headers=h, files={"file": ("cv.pdf", make_pdf(), "application/pdf")}
        )
    ).json()
    job = (await client.post("/jobs", headers=h, json={"text": JD_TEXT})).json()
    await client.post("/matches", headers=h, json={"resume_id": resume["id"], "jd_id": job["id"]})

    interview = await create(
        client, h, preset="sde1-product", resume_id=resume["id"], jd_id=job["id"]
    )
    iid = interview["id"]
    assert interview["progress"]["total_questions"] == 8
    assert interview["progress"]["phase"] == "ask_ready"

    seen_project_question = False
    for _ in range(30):  # 8 items + at most 2 follow-ups each
        q = await next_question(client, h, iid)
        seen_project_question |= "CampusCart" in q["question"] or "FaceAttend" in q["question"]
        r = await answer(client, h, iid, await good_answer(db, q))
        assert r.status_code == 200, r.text
        result = r.json()
        assert 0 <= result["evaluation"]["overall"] <= 10
        if result["status"] == "finished":
            break
    assert result["status"] == "finished"
    assert seen_project_question  # the deep-dive part used the resume's projects

    report = (await client.get(f"/interviews/{iid}/report", headers=h)).json()
    assert len(report["per_question"]) >= 8
    assert report["overall_score"] > 0
    assert "projects" in report["per_topic"] and "hr-behavioural" in report["per_topic"]
    assert report["next_steps"]
    # mastery was recorded for the topics that were asked
    topics = set(await db.scalars(select(TopicMastery.topic)))
    assert "projects" in topics


async def test_shallow_answers_get_at_most_two_followups(
    client: httpx.AsyncClient, kb: None
) -> None:
    h = bearer(await register(client))
    iid = (await create(client, h, type="technical", num_questions=1))["id"]

    first = await next_question(client, h, iid)
    assert first["is_followup"] is False
    statuses = []
    for expected_followup in (True, True):
        r = await answer(client, h, iid, SHALLOW)
        statuses.append(r.json()["status"])
        q = await next_question(client, h, iid)
        assert q["is_followup"] is expected_followup
        assert q["progress"]["question_number"] == 1  # still the same plan item
    final = await answer(client, h, iid, SHALLOW)
    assert statuses == ["active", "active"]
    assert final.json()["status"] == "finished"  # two follow-ups used, last item -> finish


async def test_good_answer_moves_to_next_question(
    client: httpx.AsyncClient, db: AsyncSession, kb: None
) -> None:
    h = bearer(await register(client))
    iid = (await create(client, h, type="technical", num_questions=2))["id"]
    q1 = await next_question(client, h, iid)
    r = await answer(client, h, iid, await good_answer(db, q1))
    assert r.json()["evaluation"]["overall"] >= 6
    q2 = await next_question(client, h, iid)
    assert q2["is_followup"] is False
    assert q2["progress"]["question_number"] == 2
    assert q2["turn_id"] != q1["turn_id"]


async def test_double_answer_gets_409(client: httpx.AsyncClient, kb: None) -> None:
    h = bearer(await register(client))
    iid = (await create(client, h, type="technical", num_questions=2))["id"]
    await next_question(client, h, iid)
    assert (await answer(client, h, iid, "first")).status_code == 200
    assert (await answer(client, h, iid, "second")).status_code == 409


async def test_concurrent_answers_only_one_wins(client: httpx.AsyncClient, kb: None) -> None:
    h = bearer(await register(client))
    iid = (await create(client, h, type="technical", num_questions=2))["id"]
    await next_question(client, h, iid)
    results = await asyncio.gather(answer(client, h, iid, "a"), answer(client, h, iid, "b"))
    assert sorted(r.status_code for r in results) == [200, 409]


async def test_refresh_resends_the_same_question(client: httpx.AsyncClient, kb: None) -> None:
    h = bearer(await register(client))
    iid = (await create(client, h, type="hr", num_questions=2))["id"]
    first = await next_question(client, h, iid)
    again = await next_question(client, h, iid)
    assert again["turn_id"] == first["turn_id"] and again["question"] == first["question"]
    detail = (await client.get(f"/interviews/{iid}", headers=h)).json()
    assert len(detail["turns"]) == 1


async def test_hint_once_and_skip(client: httpx.AsyncClient, kb: None) -> None:
    h = bearer(await register(client))
    iid = (await create(client, h, type="technical", num_questions=2))["id"]
    assert (await client.post(f"/interviews/{iid}/hint", headers=h)).status_code == 409  # none open
    await next_question(client, h, iid)
    hint = await client.post(f"/interviews/{iid}/hint", headers=h)
    assert hint.status_code == 200 and "costs 1 point" in hint.json()["hint"]
    assert (await client.post(f"/interviews/{iid}/hint", headers=h)).status_code == 409

    skipped = await client.post(f"/interviews/{iid}/skip", headers=h)
    assert skipped.status_code == 200
    body = skipped.json()
    assert body["evaluation"]["overall"] == 0
    assert body["progress"]["question_number"] == 2  # skipping never triggers a follow-up


async def test_finish_is_idempotent_and_report_rules(client: httpx.AsyncClient, kb: None) -> None:
    h = bearer(await register(client))
    iid = (await create(client, h, type="technical", num_questions=3))["id"]
    assert (await client.get(f"/interviews/{iid}/report", headers=h)).status_code == 409
    q = await next_question(client, h, iid)
    await answer(client, h, iid, "Some answer about " + q["question"])

    first = await client.post(f"/interviews/{iid}/finish", headers=h)
    second = await client.post(f"/interviews/{iid}/finish", headers=h)
    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()
    assert len(first.json()["per_question"]) == 1

    assert (await answer(client, h, iid, "late")).status_code == 409
    events = parse_sse((await client.get(f"/interviews/{iid}/stream", headers=h)).text)
    assert events == [("done", {"status": "finished"})]
    listing = (await client.get("/interviews", headers=h)).json()
    assert listing["items"][0]["status"] == "finished"
    assert listing["items"][0]["overall_score"] is not None


async def test_deep_dive_needs_projects_and_uses_them(client: httpx.AsyncClient) -> None:
    h = bearer(await register(client))
    no_resume = await client.post("/interviews", headers=h, json={"type": "deep_dive"})
    assert no_resume.status_code == 422

    files = {"file": ("cv.pdf", make_pdf(), "application/pdf")}
    resume = (await client.post("/resumes", headers=h, files=files)).json()
    iid = (await create(client, h, type="deep_dive", num_questions=4, resume_id=resume["id"]))["id"]
    questions = []
    for _ in range(4):
        q = await next_question(client, h, iid)
        questions.append(q["question"])
        await client.post(f"/interviews/{iid}/skip", headers=h)
    assert all("CampusCart" in q or "FaceAttend" in q for q in questions)
    assert len(set(questions)) == 4  # different angles


async def test_daily_limit_and_validation(
    client: httpx.AsyncClient, settings: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    h = bearer(await register(client))
    assert (await client.post("/interviews", headers=h, json={"preset": "nope"})).status_code == 422
    other_users_resume = str(uuid.uuid4())
    r = await client.post("/interviews", headers=h, json={"resume_id": other_users_resume})
    assert r.status_code == 404

    monkeypatch.setattr(settings, "max_sessions_per_day", 1)
    await create(client, h, type="hr", num_questions=1)
    blocked = await client.post("/interviews", headers=h, json={"type": "hr"})
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) > 0


async def test_stream_reports_ai_errors(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    h = bearer(await register(client))
    iid = (await create(client, h, type="hr", num_questions=1))["id"]

    def broken(messages: list[llm.Message]) -> str:
        raise llm.LLMError("down")

    monkeypatch.setitem(llm.fake_responders, "ask", broken)
    events = parse_sse((await client.get(f"/interviews/{iid}/stream", headers=h)).text)
    assert events[-1][0] == "error"


async def test_questions_are_not_repeated_across_sessions(
    client: httpx.AsyncClient, db: AsyncSession, kb: None
) -> None:
    h = bearer(await register(client))
    asked: list[str] = []
    for _ in range(2):
        iid = (await create(client, h, type="hr", num_questions=3))["id"]
        for _ in range(3):
            q = await next_question(client, h, iid)
            turn = await db.get(Turn, uuid.UUID(q["turn_id"]))
            assert turn is not None
            asked += list(turn.source_ids)
            await client.post(f"/interviews/{iid}/skip", headers=h)
    assert len(asked) == 6
    assert len(set(asked)) == 6  # 8 HR questions in the bank, none shown twice


async def test_ai_outage_during_scoring_keeps_the_question_open(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch, kb: None
) -> None:
    """Resilience: if the AI fails while scoring, the user gets a friendly 503 and can simply
    submit again: nothing was saved, the question is still waiting for an answer."""
    h = bearer(await register(client))
    iid = (await create(client, h, type="technical", num_questions=2))["id"]
    await next_question(client, h, iid)

    def down(messages: list[llm.Message]) -> dict[str, object]:
        raise llm.LLMError("provider down")

    with monkeypatch.context() as m:
        m.setitem(llm.fake_responders, "evaluate", down)
        failed = await answer(client, h, iid, "my answer")
    assert failed.status_code == 503
    assert "try again" in failed.json()["detail"].lower()

    retry = await answer(client, h, iid, "my answer")
    assert retry.status_code == 200


async def test_share_link_is_public_read_only_and_expiring(
    client: httpx.AsyncClient, db: AsyncSession, monkeypatch: pytest.MonkeyPatch, kb: None
) -> None:
    from app import security

    tokens = await register(client)
    h = bearer(tokens)
    iid = (await create(client, h, type="hr", num_questions=1))["id"]
    assert (await client.post(f"/interviews/{iid}/share", headers=h)).status_code == 409
    await next_question(client, h, iid)
    await client.post(f"/interviews/{iid}/skip", headers=h)

    share = (await client.post(f"/interviews/{iid}/share", headers=h)).json()
    token = share["path"].removeprefix("/r/")
    public = await client.get(f"/interviews/shared/{token}")  # no Authorization header
    assert public.status_code == 200
    body = public.json()
    assert body["report"]["session_id"] == iid and body["type"] == "hr"
    assert "email" not in public.text  # no personal account data in the shared view

    for bad in ("garbage", tokens["access_token"]):  # an access token is not a share token
        assert (await client.get(f"/interviews/shared/{bad}")).status_code == 404

    monkeypatch.setattr(security, "SHARE_LINK_DAYS", -1)
    expired = (await client.post(f"/interviews/{iid}/share", headers=h)).json()["path"][3:]
    assert (await client.get(f"/interviews/shared/{expired}")).status_code == 404

    # deleting the account (and so the interview) kills existing links
    await client.delete("/users/me", headers=h)
    assert (await client.get(f"/interviews/shared/{token}")).status_code == 404
