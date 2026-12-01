import httpx
import pytest

from tests.conftest import PASSWORD, register


@pytest.fixture(autouse=True)
def _enable_limits(settings: object, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "rate_limit_enabled", True)


async def test_login_limited_per_email_with_retry_after(
    client: httpx.AsyncClient, settings: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "rate_limit_login_email", "3/minute")
    await register(client)
    body = {"email": "alice@example.com", "password": "wrong"}
    codes = [(await client.post("/auth/login", json=body)).status_code for _ in range(3)]
    assert codes == [401, 401, 401]

    blocked = await client.post("/auth/login", json={**body, "password": PASSWORD})
    assert blocked.status_code == 429
    assert 1 <= int(blocked.headers["Retry-After"]) <= 60

    # a different email is not affected by alice's counter
    other = await client.post("/auth/login", json={"email": "bob@example.com", "password": "x"})
    assert other.status_code == 401


async def test_login_limited_per_ip(
    client: httpx.AsyncClient, settings: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "rate_limit_login_ip", "2/minute")
    for i in range(2):
        r = await client.post("/auth/login", json={"email": f"u{i}@example.com", "password": "x"})
        assert r.status_code == 401
    r = await client.post("/auth/login", json={"email": "u9@example.com", "password": "x"})
    assert r.status_code == 429


async def test_register_limited_per_ip(
    client: httpx.AsyncClient, settings: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "rate_limit_register", "2/hour")
    await register(client, "a@example.com")
    await register(client, "b@example.com")
    r = await client.post(
        "/auth/register",
        json={"email": "c@example.com", "full_name": "C", "password": PASSWORD},
    )
    assert r.status_code == 429


async def test_forgot_password_limited_per_email(
    client: httpx.AsyncClient, settings: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "rate_limit_forgot_password", "1/hour")
    body = {"email": "nobody@example.com"}
    assert (await client.post("/auth/forgot-password", json=body)).status_code == 202
    assert (await client.post("/auth/forgot-password", json=body)).status_code == 429
