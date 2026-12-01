"""The `openai` provider code paths, exercised with a stub client (no network, no cost)."""

from collections.abc import AsyncIterator
from types import SimpleNamespace as NS
from typing import Any

import pytest
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import UsageLog
from app.services import llm, mail, speech


class Verdict(BaseModel):
    score: int


class StubClient:
    """Mimics the parts of openai.AsyncOpenAI that llm.py and speech.py use."""

    def __init__(self, parsed: list[Any]) -> None:
        self.parsed = parsed
        self.chat = NS(completions=NS(parse=self._parse, create=self._create))
        self.embeddings = NS(create=self._embed)
        self.audio = NS(transcriptions=NS(create=self._transcribe))

    async def _parse(self, **kwargs: Any) -> Any:
        message = NS(parsed=self.parsed.pop(0))
        return NS(choices=[NS(message=message)], usage=NS(prompt_tokens=100, completion_tokens=20))

    async def _create(self, **kwargs: Any) -> AsyncIterator[Any]:
        async def gen() -> AsyncIterator[Any]:
            for word in ("Tell ", "me ", "about ", "B-trees."):
                yield NS(usage=None, choices=[NS(delta=NS(content=word))])
            yield NS(usage=NS(prompt_tokens=50, completion_tokens=4), choices=[])

        return gen()

    async def _embed(self, model: str, input: list[str]) -> Any:
        data = [NS(index=i, embedding=[float(i)] * 3) for i in reversed(range(len(input)))]
        return NS(data=data, usage=NS(prompt_tokens=7))

    async def _transcribe(self, model: str, file: Any) -> Any:
        return NS(text="  hello world  ")


@pytest.fixture
def openai_mode(settings: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "llm_provider", "openai")
    monkeypatch.setattr(settings, "openai_chat_model", "chat-model")


def use_stub(monkeypatch: pytest.MonkeyPatch, parsed: list[Any] | None = None) -> None:
    stub = StubClient(parsed or [])
    monkeypatch.setattr(llm, "_client", lambda: stub)


async def test_structured_success_logs_tokens_and_cost(
    openai_mode: None, monkeypatch: pytest.MonkeyPatch, db: AsyncSession
) -> None:
    use_stub(monkeypatch, [{"score": 8}])
    result = await llm.chat_structured(Verdict, [], feature="evaluate")
    assert result.score == 8
    row = await db.scalar(select(UsageLog))
    assert row is not None
    assert (row.feature, row.model, row.prompt_tokens, row.completion_tokens) == (
        "evaluate",
        "chat-model",
        100,
        20,
    )
    assert row.cost_usd > 0


async def test_structured_invalid_output_retried_once_then_fails(
    openai_mode: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_stub(monkeypatch, [{"score": "not a number"}, {"score": 5}])
    assert (await llm.chat_structured(Verdict, [], feature="x")).score == 5

    use_stub(monkeypatch, [None, {"wrong": 1}])
    with pytest.raises(llm.LLMError):
        await llm.chat_structured(Verdict, [], feature="x")


async def test_stream_yields_chunks_and_logs_usage(
    openai_mode: None, monkeypatch: pytest.MonkeyPatch, db: AsyncSession
) -> None:
    use_stub(monkeypatch)
    text = "".join([c async for c in llm.chat_stream([], feature="ask")])
    assert text == "Tell me about B-trees."
    row = await db.scalar(select(UsageLog))
    assert row is not None and row.completion_tokens == 4


async def test_embeddings_keep_input_order(
    openai_mode: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_stub(monkeypatch)
    vectors = await llm.embed(["a", "b", "c"])
    assert vectors == [[0.0] * 3, [1.0] * 3, [2.0] * 3]


async def test_transcribe_openai(openai_mode: None, monkeypatch: pytest.MonkeyPatch) -> None:
    use_stub(monkeypatch)
    monkeypatch.setattr(speech, "_client", llm._client)
    assert await speech.transcribe(b"abc", "a.webm") == "hello world"


async def test_smtp_send(settings: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    class FakeSMTP:
        def __init__(self, host: str, port: int, timeout: int) -> None:
            calls.append(f"connect {host}:{port}")

        def __enter__(self) -> "FakeSMTP":
            return self

        def __exit__(self, *a: object) -> None:
            calls.append("quit")

        def starttls(self) -> None:
            calls.append("starttls")

        def login(self, user: str, password: str) -> None:
            calls.append(f"login {user}")

        def send_message(self, msg: object) -> None:
            calls.append("send")

    monkeypatch.setattr("smtplib.SMTP", FakeSMTP)
    monkeypatch.setattr(settings, "smtp_starttls", True)
    monkeypatch.setattr(settings, "smtp_user", "apikey")
    await mail.send_password_reset("a@example.com", "A", "tok")
    assert calls == ["connect 127.0.0.1:1025", "starttls", "login apikey", "send", "quit"]
