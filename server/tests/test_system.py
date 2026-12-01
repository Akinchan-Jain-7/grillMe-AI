"""Health/readiness, middleware behaviour and config safety checks."""

import json
import logging
from collections.abc import AsyncIterator

import httpx
import pytest
from pydantic import ValidationError
from starlette.types import Receive, Scope, Send

from app.config import DEFAULT_JWT_SECRET, Settings
from app.middleware import BodySizeLimitMiddleware, JsonFormatter, request_id_var
from app.services import cache


async def test_health(client: httpx.AsyncClient) -> None:
    r = await client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


async def test_ready_ok(client: httpx.AsyncClient) -> None:
    r = await client.get("/ready")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "checks": {"database": "ok"}}


async def test_ready_reports_redis_down(
    client: httpx.AsyncClient, settings: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "redis_url", "redis://127.0.0.1:1/0")

    async def down() -> bool:
        return False

    monkeypatch.setattr(cache, "ping", down)
    r = await client.get("/ready")
    assert r.status_code == 503
    assert r.json()["checks"]["redis"] == "error"


async def test_request_id_generated_and_echoed(client: httpx.AsyncClient) -> None:
    generated = await client.get("/health")
    assert len(generated.headers["X-Request-ID"]) == 32

    kept = await client.get("/health", headers={"X-Request-ID": "abc-123"})
    assert kept.headers["X-Request-ID"] == "abc-123"

    unsafe = await client.get("/health", headers={"X-Request-ID": "bad id\n<script>"})
    assert unsafe.headers["X-Request-ID"] != "bad id\n<script>"


async def test_security_headers(client: httpx.AsyncClient) -> None:
    r = await client.get("/health")
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert r.headers["Referrer-Policy"] == "no-referrer"
    assert "default-src 'none'" in r.headers["Content-Security-Policy"]
    assert "Strict-Transport-Security" not in r.headers  # only in prod


async def test_cors_allow_list(client: httpx.AsyncClient) -> None:
    preflight = {"Access-Control-Request-Method": "POST"}
    ok = await client.options(
        "/auth/login", headers={"Origin": "http://127.0.0.1:5173", **preflight}
    )
    assert ok.headers.get("access-control-allow-origin") == "http://127.0.0.1:5173"
    evil = await client.options("/auth/login", headers={"Origin": "https://evil.test", **preflight})
    assert "access-control-allow-origin" not in evil.headers


async def test_body_size_limit() -> None:
    async def echo(scope: Scope, receive: Receive, send: Send) -> None:
        body = b""
        while True:
            message = await receive()
            body += message.get("body", b"")
            if not message.get("more_body"):
                break
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": str(len(body)).encode()})

    limited = BodySizeLimitMiddleware(echo, max_bytes=100)
    transport = httpx.ASGITransport(app=limited)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
        assert (await c.post("/", content=b"x" * 100)).text == "100"

        too_big = await c.post("/", content=b"x" * 500)
        assert too_big.status_code == 413
        assert too_big.json() == {"detail": "Request body too large"}

        # Content-Length can be missing (chunked upload): bytes are counted as they arrive.
        async def chunks() -> AsyncIterator[bytes]:
            for _ in range(5):
                yield b"y" * 50

        assert (await c.post("/", content=chunks())).status_code == 413


async def test_json_log_line_has_request_id() -> None:
    token = request_id_var.set("rid-1")
    try:
        record = logging.LogRecord("x", logging.INFO, "f", 1, "hello", None, None)
        record.fields = {"path": "/x"}
        line = json.loads(JsonFormatter().format(record))
    finally:
        request_id_var.reset(token)
    assert line["request_id"] == "rid-1"
    assert line["msg"] == "hello" and line["path"] == "/x"


async def test_prod_refuses_default_or_weak_jwt_secret() -> None:
    with pytest.raises(ValidationError):
        Settings(app_env="prod", jwt_secret=DEFAULT_JWT_SECRET)
    with pytest.raises(ValidationError):
        Settings(app_env="prod", jwt_secret="short")
    with pytest.raises(ValidationError):
        Settings(app_env="prod", jwt_secret="x" * 40, llm_provider="openai", openai_api_key="")
    assert Settings(app_env="prod", jwt_secret="x" * 40).is_prod


async def test_cors_origins_parsed() -> None:
    s = Settings(cors_origins=" https://a.test , https://b.test,")
    assert s.cors_origin_list == ["https://a.test", "https://b.test"]
