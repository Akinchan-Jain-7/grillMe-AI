"""Practice mode, voice answers, dashboard, admin, demo login and the demo seed."""

import uuid
from datetime import date, timedelta
from typing import Any

import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import InterviewSession, PracticeAttempt, TopicMastery, Turn, User
from app.services import cache, reports, retriever, speech
from scripts.ingest import ingest
from scripts.seed_demo import DEMO_EMAIL, seed
from tests.conftest import bearer, make_admin, register
from tests.interview_helpers import next_question

WEBM = b"\x1aE\xdf\xa3" + b"\x00" * 500


@pytest.fixture
async def kb(db: AsyncSession) -> None:
    await ingest(db)


# --- practice ------------------------------------------------------------------------------


async def test_daily_set_is_five_questions_and_stable(client: httpx.AsyncClient, kb: None) -> None:
    h = bearer(await register(client))
    first = (await client.get("/practice/today", headers=h)).json()
    assert len(first["items"]) == 5
    assert len({i["question_id"] for i in first["items"]}) == 5
    assert all(i["attempt"] is None for i in first["items"])
    again = (await client.get("/practice/today", headers=h)).json()
    assert [i["question_id"] for i in again["items"]] == [i["question_id"] for i in first["items"]]


async def test_weak_and_due_topics_come_first(
    client: httpx.AsyncClient, db: AsyncSession, kb: None
) -> None:
    h = bearer(await register(client))
    user = await db.scalar(select(User))
    assert user is not None
    db.add(TopicMastery(user_id=user.id, topic="cn", score=2.0, attempts=1, ease=2.0))
    await db.commit()
    items = (await client.get("/practice/today", headers=h)).json()["items"]
    assert items[0]["topic"] == "cn"


async def test_practice_answer_rules(client: httpx.AsyncClient, db: AsyncSession, kb: None) -> None:
    h = bearer(await register(client))
    items = (await client.get("/practice/today", headers=h)).json()["items"]
    qid = items[0]["question_id"]

    r = await client.post(f"/practice/{qid}/answer", headers=h, json={"text": "My answer " * 20})
    assert r.status_code == 200, r.text
    assert 0 <= r.json()["overall"] <= 10
    assert r.json()["ideal_answer"]

    again = await client.post(f"/practice/{qid}/answer", headers=h, json={"text": "again"})
    assert again.status_code == 409
    not_today = await client.post(f"/practice/{uuid.uuid4()}/answer", headers=h, json={"text": "x"})
    assert not_today.status_code == 404

    today = (await client.get("/practice/today", headers=h)).json()["items"]
    assert today[0]["attempt"] is not None  # the answer shows up in today's set
    assert await db.scalar(select(func.count()).select_from(TopicMastery)) == 1

    # someone else can't answer from my set
    other = bearer(await register(client, "bob@example.com", "Bob"))
    theirs = await client.post(f"/practice/{qid}/answer", headers=other, json={"text": "x"})
    assert theirs.status_code in (404, 200)  # 200 only if it's also in Bob's own set
    attempts = await db.scalars(select(PracticeAttempt.user_id))
    assert len(set(attempts)) <= 2


async def test_practised_questions_are_excluded_for_seven_days(
    client: httpx.AsyncClient, db: AsyncSession, kb: None
) -> None:
    h = bearer(await register(client))
    qid = (await client.get("/practice/today", headers=h)).json()["items"][0]["question_id"]
    await client.post(f"/practice/{qid}/answer", headers=h, json={"text": "answer"})
    user = await db.scalar(select(User))
    assert user is not None
    assert qid in await retriever.recently_asked_question_ids(db, user.id)


async def test_practice_set_survives_cache_loss(client: httpx.AsyncClient, kb: None) -> None:
    h = bearer(await register(client))
    items = (await client.get("/practice/today", headers=h)).json()["items"]
    answered = items[0]["question_id"]
    await client.post(f"/practice/{answered}/answer", headers=h, json={"text": "answer"})
    cache.clear_memory()  # e.g. the API restarted mid-day
    rebuilt = (await client.get("/practice/today", headers=h)).json()["items"]
    assert rebuilt[0]["question_id"] == answered and rebuilt[0]["attempt"] is not None


# --- voice answers ---------------------------------------------------------------------------


async def test_validate_audio() -> None:
    assert speech.validate_audio(WEBM) == "webm"
    assert speech.validate_audio(b"OggS" + b"\x00" * 200) == "ogg"
    assert speech.validate_audio(b"RIFF\x00\x00\x00\x00WAVE" + b"\x00" * 200) == "wav"
    assert speech.validate_audio(b"\x00\x00\x00\x20ftypM4A " + b"\x00" * 200) == "m4a"
    with pytest.raises(speech.AudioError) as err:
        speech.validate_audio(b"%PDF-" + b"\x00" * 200)
    assert err.value.status == 415
    with pytest.raises(speech.AudioError) as err:
        speech.validate_audio(b"\x1aE\xdf\xa3")
    assert err.value.status == 422
    with pytest.raises(speech.AudioError) as err:
        speech.validate_audio(WEBM + b"\x00" * speech.MAX_AUDIO_BYTES)
    assert err.value.status == 413


async def test_voice_answer_is_transcribed_and_scored(
    client: httpx.AsyncClient, db: AsyncSession, kb: None
) -> None:
    h = bearer(await register(client))
    iid = (
        await client.post("/interviews", headers=h, json={"type": "hr", "num_questions": 2})
    ).json()["id"]
    q = await next_question(client, h, iid)
    files = {"file": ("answer.webm", WEBM, "audio/webm")}
    r = await client.post(f"/interviews/{iid}/answer-audio", headers=h, files=files)
    assert r.status_code == 200, r.text
    assert "fake transcript" in r.json()["transcript"]
    turn = await db.get(Turn, uuid.UUID(q["turn_id"]))
    assert turn is not None and turn.answer_mode == "voice"

    bad = {"file": ("a.webm", b"not audio at all" * 20, "audio/webm")}
    assert (
        await client.post(f"/interviews/{iid}/answer-audio", headers=h, files=bad)
    ).status_code == 415


# --- dashboard ---------------------------------------------------------------------------------


async def test_count_streak() -> None:
    today = date(2026, 12, 2)
    days = {today, today - timedelta(1), today - timedelta(2), today - timedelta(5)}
    assert reports.count_streak(days, today) == 3
    assert reports.count_streak(days - {today}, today) == 2  # not practised yet today
    assert reports.count_streak(set(), today) == 0


async def test_dashboard_for_seeded_demo(client: httpx.AsyncClient, db: AsyncSession) -> None:
    await seed(db)
    tokens = (await client.post("/auth/demo")).json()
    r = await client.get("/dashboard", headers=bearer(tokens))
    assert r.status_code == 200
    body = r.json()
    assert [round(p["score"], 1) for p in body["score_trend"]] == sorted(
        round(p["score"], 1) for p in body["score_trend"]
    )  # the seeded scores improve over time
    assert len(body["score_trend"]) == 3
    assert {m["topic"] for m in body["mastery"]} >= {"dsa", "dbms", "os"}
    assert body["streak_days"] >= 1
    assert len(body["recent"]) == 3


async def test_dashboard_empty_for_new_user(client: httpx.AsyncClient) -> None:
    h = bearer(await register(client))
    body = (await client.get("/dashboard", headers=h)).json()
    assert body == {
        "score_trend": [],
        "mastery": [],
        "sessions_this_week": 0,
        "streak_days": 0,
        "recent": [],
    }


async def test_report_building_handles_unsaved_rows() -> None:
    """Regression: turns not flushed yet have None for server-default booleans."""
    session = InterviewSession(state={"turn_topics": {"0": "os"}})
    turn = Turn(index=0, question="q", scores={"overall": 6.0, "depth": 6})
    report = reports.build_report(session, [turn])
    assert report["skipped"] == 0 and report["per_question"][0]["used_hint"] is False


# --- admin --------------------------------------------------------------------------------------


async def test_admin_usage_and_reingest(client: httpx.AsyncClient, db: AsyncSession) -> None:
    h = bearer(await register(client, "admin@example.com", "Admin"))
    await make_admin(db, "admin@example.com")
    await client.post("/resumes", headers=h, files={"file": ("x.pdf", b"x", "application/pdf")})
    reingest = await client.post("/admin/reingest", headers=h)
    assert reingest.status_code == 200
    assert reingest.json()["kb_version"] == 1 and reingest.json()["chunks_total"] > 0

    usage = await client.get("/admin/usage", headers=h, params={"days": 7})
    assert usage.status_code == 200
    body = usage.json()
    assert body["total_calls"] >= 1  # ingest embedded the knowledge base
    assert body["users"] == 1
    assert {f["feature"] for f in body["per_feature"]} >= {"ingest"}
    assert (await client.get("/admin/usage", headers=h, params={"days": 0})).status_code == 422


# --- demo account ---------------------------------------------------------------------------


async def test_seeded_accounts_can_log_in_with_the_form(
    client: httpx.AsyncClient, db: AsyncSession, settings: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Regression: the seed once used `.local` addresses, which EmailStr rejects (422)."""
    monkeypatch.setattr(settings, "admin_password", "seeded-admin-pass")
    await seed(db)
    for email, password in (
        (settings.admin_email, "seeded-admin-pass"),
        (DEMO_EMAIL, settings.demo_password),
    ):
        r = await client.post("/auth/login", json={"email": email, "password": password})
        assert r.status_code == 200, (email, r.text)


async def test_demo_login_needs_seed_and_is_read_only(
    client: httpx.AsyncClient, db: AsyncSession, settings: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert (await client.post("/auth/demo")).status_code == 404
    monkeypatch.setattr(settings, "admin_password", "seeded-admin-pass")
    result = await seed(db)
    assert result["demo"] == DEMO_EMAIL and result["admin"] == settings.admin_email

    tokens = (await client.post("/auth/demo")).json()
    h = bearer(tokens)
    me = (await client.get("/users/me", headers=h)).json()
    assert me["is_demo"] is True
    assert (await client.delete("/users/me", headers=h)).status_code == 403

    # Regression: a visitor's real resume ended up in the demo, visible to everyone.
    files = {"file": ("cv.pdf", b"%PDF-1.4", "application/pdf")}
    assert (await client.post("/resumes", headers=h, files=files)).status_code == 403
    job = await client.post("/jobs", headers=h, json={"text": "Python developer. " * 5})
    assert job.status_code == 403
    for kind in ("resumes", "jobs"):
        items = (await client.get(f"/{kind}", headers=h)).json()["items"]
        assert len(items) == 1
        url = f"/{kind}/{items[0]['id']}"
        assert (await client.delete(url, headers=h)).status_code == 403

    # the demo has its own, smaller daily interview limit
    monkeypatch.setattr(settings, "demo_max_sessions_per_day", 1)
    ok = await client.post("/interviews", headers=h, json={"type": "hr", "num_questions": 1})
    assert ok.status_code == 201
    blocked = await client.post("/interviews", headers=h, json={"type": "hr"})
    assert blocked.status_code == 429

    # re-seeding resets the demo data instead of duplicating it
    await seed(db)
    demo_count = await db.scalar(select(func.count()).select_from(User).where(User.is_demo))
    assert demo_count == 1
    admin = await db.scalar(select(User).where(User.email == settings.admin_email))
    assert admin is not None and admin.role == "admin"
