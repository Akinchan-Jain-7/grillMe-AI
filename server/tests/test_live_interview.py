"""Live (spoken) interviews: quick reactions between turns, answers scored when it ends."""

import asyncio
import base64
import uuid
from collections.abc import AsyncIterator
from types import SimpleNamespace as NS
from typing import Any

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from websockets.exceptions import WebSocketException

from app.models import TopicMastery, Turn, UsageLog
from app.services import evaluator, interviewer, llm, speech
from scripts.ingest import ingest
from tests.conftest import bearer, register
from tests.interview_helpers import answer, next_question, parse_sse

LONG = "I would add an index on the lookup column, measure the query plan and cache hot rows."
SHORT = "I am not sure."


@pytest.fixture
async def kb(db: AsyncSession) -> None:
    await ingest(db)


async def start_live(client: httpx.AsyncClient, n: int) -> tuple[dict[str, str], str]:
    h = bearer(await register(client))
    body = {"type": "technical", "num_questions": n, "live": True}
    r = await client.post("/interviews", headers=h, json=body)
    assert r.status_code == 201, r.text
    assert r.json()["progress"]["live"] is True
    return h, r.json()["id"]


async def test_live_interview_reacts_then_scores_at_the_end(
    client: httpx.AsyncClient, db: AsyncSession, kb: None
) -> None:
    h, iid = await start_live(client, 2)

    first = await next_question(client, h, iid)
    assert first["reaction"] == interviewer.LIVE_GREETING
    r = await answer(client, h, iid, SHORT)
    assert r.status_code == 200, r.text
    assert r.json()["evaluation"] is None  # no scorecard in the middle of the conversation
    assert (await answer(client, h, iid, SHORT)).status_code == 409

    followup = await next_question(client, h, iid)
    assert followup["is_followup"] is True
    assert followup["reaction"] == "Okay, let me dig into that."
    await answer(client, h, iid, LONG)

    second = await next_question(client, h, iid)
    assert second["is_followup"] is False
    assert second["progress"]["question_number"] == 2
    r = await answer(client, h, iid, LONG)
    assert (r.json()["status"], r.json()["progress"]["phase"]) == ("active", "wrap_up")

    # Nothing has been scored yet, and a refresh gets the goodbye again.
    turns = list(await db.scalars(select(Turn).where(Turn.session_id == uuid.UUID(iid))))
    assert len(turns) == 3 and all(t.scores is None for t in turns)
    for _ in range(2):
        events = parse_sse((await client.get(f"/interviews/{iid}/stream", headers=h)).text)
        assert events[0] == ("closing", {"text": interviewer.LIVE_CLOSING})

    report = (await client.post(f"/interviews/{iid}/finish", headers=h)).json()
    assert len(report["per_question"]) == 3
    assert report["overall_score"] > 0
    again = (await client.post(f"/interviews/{iid}/finish", headers=h)).json()
    assert again == report
    attempts = list(await db.scalars(select(TopicMastery.attempts)))
    assert sum(attempts) == 3  # each answer counted exactly once


async def test_ending_a_live_interview_early_scores_only_what_was_answered(
    client: httpx.AsyncClient, kb: None
) -> None:
    h, iid = await start_live(client, 3)
    await next_question(client, h, iid)
    await answer(client, h, iid, LONG)
    second = await next_question(client, h, iid)
    assert (await client.post(f"/interviews/{iid}/skip", headers=h)).status_code == 200
    third = await next_question(client, h, iid)
    assert third["reaction"] == interviewer.LIVE_SKIPPED
    assert third["question"] != second["question"]
    report = (await client.post(f"/interviews/{iid}/finish", headers=h)).json()
    assert len(report["per_question"]) == 2


async def test_a_failed_score_keeps_the_others_and_can_be_retried(
    client: httpx.AsyncClient, db: AsyncSession, kb: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    h, iid = await start_live(client, 2)
    for _ in range(2):
        await next_question(client, h, iid)
        await answer(client, h, iid, LONG)

    real, calls = evaluator.evaluate, 0

    async def flaky(**kwargs: Any) -> evaluator.Evaluation:
        nonlocal calls
        calls += 1
        if calls == 2:
            raise llm.LLMError("down")
        return await real(**kwargs)

    monkeypatch.setattr(evaluator, "evaluate", flaky)
    assert (await client.post(f"/interviews/{iid}/finish", headers=h)).status_code == 503
    assert (await client.get(f"/interviews/{iid}/report", headers=h)).status_code == 409
    r = await client.post(f"/interviews/{iid}/finish", headers=h)
    assert r.status_code == 200, r.text
    assert calls == 3  # only the missing answer was scored again
    assert len(r.json()["per_question"]) == 2
    assert sum(await db.scalars(select(TopicMastery.attempts))) == 2


async def test_answers_are_scored_concurrently(
    client: httpx.AsyncClient, kb: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    h, iid = await start_live(client, 3)
    for _ in range(3):
        await next_question(client, h, iid)
        await answer(client, h, iid, LONG)
    real, running, most = evaluator.evaluate, 0, 0

    async def tracked(**kwargs: Any) -> evaluator.Evaluation:
        nonlocal running, most
        running += 1
        most = max(most, running)
        await asyncio.sleep(0.05)
        running -= 1
        return await real(**kwargs)

    monkeypatch.setattr(evaluator, "evaluate", tracked)
    assert (await client.post(f"/interviews/{iid}/finish", headers=h)).status_code == 200
    assert most == 3


async def test_speech_endpoint(
    client: httpx.AsyncClient, kb: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    h, iid = await start_live(client, 1)
    url = f"/interviews/{iid}/speech"
    assert (await client.get(url, headers=h)).status_code == 409  # nothing asked yet
    question = await next_question(client, h, iid)
    assert (await client.get(url, headers=h)).status_code == 204  # fake: browser voice

    spoken: list[str] = []

    async def synthesize(text: str, **_: Any) -> AsyncIterator[bytes]:
        spoken.append(text)

        async def chunks() -> AsyncIterator[bytes]:
            yield b"ab"
            yield b"cd"

        return chunks()

    monkeypatch.setattr(speech, "synthesize", synthesize)
    r = await client.get(url, headers=h)
    assert (r.status_code, r.headers["content-type"], r.content) == (200, "audio/pcm", b"abcd")
    await answer(client, h, iid, LONG)
    await client.get(url, headers=h)
    assert spoken == [
        f"{interviewer.LIVE_GREETING} {question['question']}",
        interviewer.LIVE_CLOSING,
    ]
    await client.post(f"/interviews/{iid}/finish", headers=h)
    assert (await client.get(url, headers=h)).status_code == 409


# --- the Realtime voice, with a stub connection (no network, no cost) -----------------------


class StubRealtime:
    """Mimics `client.realtime.connect(...)`: records what was sent, replays `events`."""

    def __init__(self, events: list[Any]) -> None:
        self.events = events
        self.sent: list[dict[str, Any]] = []
        self.closed = False
        self.realtime = NS(connect=lambda model: self)
        self.session = NS(update=self._record)
        self.conversation = NS(item=NS(create=self._record))
        self.response = NS(create=self._record)

    async def _record(self, **kwargs: Any) -> None:
        self.sent.append(kwargs)

    async def __aenter__(self) -> "StubRealtime":
        return self

    async def __aexit__(self, *_: object) -> None:
        self.closed = True

    async def __aiter__(self) -> Any:
        for event in self.events:
            if isinstance(event, Exception):
                raise event
            yield event


def delta(pcm: bytes) -> Any:
    return NS(type="response.output_audio.delta", delta=base64.b64encode(pcm).decode())


def done(status: str = "completed") -> Any:
    usage = NS(input_tokens=60, output_tokens=200)
    return NS(type="response.done", response=NS(status=status, usage=usage))


@pytest.fixture
def openai_mode(settings: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "llm_provider", "openai")


async def test_synthesize_streams_audio_and_logs_cost(
    openai_mode: None, monkeypatch: pytest.MonkeyPatch, db: AsyncSession
) -> None:
    stub = StubRealtime(
        [NS(type="session.created"), delta(b"\x01\x00"), delta(b"\x02\x00"), done()]
    )
    monkeypatch.setattr(speech, "_client", lambda: stub)
    audio = await speech.synthesize("Why Postgres?")
    assert audio is not None
    assert [chunk async for chunk in audio] == [b"\x01\x00", b"\x02\x00"]
    assert stub.closed
    assert stub.sent[1]["item"]["content"][0]["text"] == "Why Postgres?"
    row = await db.scalar(select(UsageLog).where(UsageLog.feature == "voice"))
    assert row is not None and (row.prompt_tokens, row.completion_tokens) == (60, 200)
    assert row.cost_usd > 0


@pytest.mark.parametrize(
    "events",
    [
        [NS(type="error")],
        [done("failed")],
        [],  # connection ended early
        [done()],  # finished without any audio
        [WebSocketException("dropped")],
        [TimeoutError()],
    ],
)
async def test_voice_failures_become_llm_errors(
    openai_mode: None, monkeypatch: pytest.MonkeyPatch, events: list[Any]
) -> None:
    monkeypatch.setattr(speech, "_client", lambda: StubRealtime(events))
    with pytest.raises(llm.LLMError):
        await speech.synthesize("Hello")


async def test_voice_that_breaks_midway_stops_and_a_listener_who_leaves_closes_it(
    openai_mode: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    broken = StubRealtime([delta(b"\x01\x00"), done("failed")])
    monkeypatch.setattr(speech, "_client", lambda: broken)
    audio = await speech.synthesize("Hello")
    assert audio is not None
    with pytest.raises(llm.LLMError):
        _ = [chunk async for chunk in audio]

    left = StubRealtime([delta(b"\x01\x00"), delta(b"\x02\x00"), done()])
    monkeypatch.setattr(speech, "_client", lambda: left)
    audio = await speech.synthesize("Hello")
    assert audio is not None
    await anext(audio)
    await audio.aclose()  # type: ignore[attr-defined]
    assert left.closed
