"""Helpers for interview tests: parse SSE streams and drive an interview."""

import json
from typing import Any

import httpx


def parse_sse(body: str) -> list[tuple[str, dict[str, Any]]]:
    events = []
    for block in body.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line)
        if "event" in lines:
            events.append((lines["event"], json.loads(lines.get("data", "{}"))))
    return events


async def next_question(
    client: httpx.AsyncClient, headers: dict[str, str], interview_id: str
) -> dict[str, Any]:
    r = await client.get(f"/interviews/{interview_id}/stream", headers=headers)
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/event-stream")
    events = parse_sse(r.text)
    questions = [data for event, data in events if event == "question"]
    assert questions, events
    assert events[-1][0] == "done"
    return questions[0]


async def answer(
    client: httpx.AsyncClient, headers: dict[str, str], interview_id: str, text: str
) -> httpx.Response:
    return await client.post(
        f"/interviews/{interview_id}/answer", headers=headers, json={"text": text}
    )
