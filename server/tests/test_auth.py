import uuid
from datetime import UTC, datetime, timedelta

import httpx
import jwt
import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app import security
from app.models import PasswordReset, RefreshToken, User
from app.services import mail
from tests.conftest import PASSWORD, bearer, register

ALICE = "alice@example.com"


async def login(client: httpx.AsyncClient, email: str, password: str) -> httpx.Response:
    return await client.post("/auth/login", json={"email": email, "password": password})


async def test_register_returns_tokens_and_lowercases_email(client: httpx.AsyncClient) -> None:
    tokens = await register(client, email="Alice@Example.COM")
    me = await client.get("/users/me", headers=bearer(tokens))
    assert me.status_code == 200
    assert me.json()["email"] == ALICE
    assert me.json()["role"] == "user"


async def test_register_duplicate_email_is_409(client: httpx.AsyncClient) -> None:
    await register(client)
    r = await client.post(
        "/auth/register",
        json={"email": "ALICE@example.com", "full_name": "A", "password": PASSWORD},
    )
    assert r.status_code == 409


@pytest.mark.parametrize(
    "body",
    [
        {"email": "a@example.com", "full_name": "A", "password": "pw-xyz"},
        {"email": "not-an-email", "full_name": "A", "password": PASSWORD},
        {"email": "a@example.com", "full_name": "A", "password": PASSWORD, "role": "admin"},
    ],
)
async def test_register_validation(client: httpx.AsyncClient, body: dict[str, str]) -> None:
    r = await client.post("/auth/register", json=body)
    assert r.status_code == 422
    assert PASSWORD not in r.text and "pw-xyz" not in r.text  # input never echoed back


async def test_password_is_stored_as_argon2id(client: httpx.AsyncClient, db: AsyncSession) -> None:
    await register(client)
    user = await db.scalar(select(User))
    assert user is not None
    assert user.password_hash.startswith("$argon2id$")


async def test_login_success_and_uniform_failures(client: httpx.AsyncClient) -> None:
    await register(client)
    ok = await login(client, ALICE, PASSWORD)
    assert ok.status_code == 200
    assert set(ok.json()) == {"access_token", "refresh_token", "token_type"}

    wrong_pw = await login(client, ALICE, "x")
    unknown = await login(client, "bob@example.com", "x")
    assert wrong_pw.status_code == unknown.status_code == 401
    assert wrong_pw.json() == unknown.json()


async def test_login_unknown_email_still_runs_password_hash(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Timing safety: an argon2 verify runs even when the email doesn't exist."""
    calls: list[str] = []
    real = security._hasher

    class Spy:
        def verify(self, h: str, p: str) -> bool:
            calls.append(h)
            return real.verify(h, p)

    monkeypatch.setattr(security, "_hasher", Spy())
    r = await login(client, "ghost@example.com", "x")
    assert r.status_code == 401
    assert calls == [security._DUMMY_HASH]


async def test_inactive_user_cannot_login_or_use_token(
    client: httpx.AsyncClient, db: AsyncSession
) -> None:
    tokens = await register(client)
    await db.execute(update(User).values(is_active=False))
    await db.commit()
    assert (await client.get("/users/me", headers=bearer(tokens))).status_code == 401
    assert (await login(client, ALICE, PASSWORD)).status_code == 401


async def test_refresh_rotation_is_single_use(client: httpx.AsyncClient) -> None:
    tokens = await register(client)
    r1 = await client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert r1.status_code == 200
    new = r1.json()
    assert new["refresh_token"] != tokens["refresh_token"]
    assert (await client.get("/users/me", headers=bearer(new))).status_code == 200

    # Re-using the old token fails...
    r2 = await client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert r2.status_code == 401
    # ...and reuse detection revoked the new one too (all sessions of the user).
    r3 = await client.post("/auth/refresh", json={"refresh_token": new["refresh_token"]})
    assert r3.status_code == 401


async def test_refresh_rejects_access_token_and_garbage(client: httpx.AsyncClient) -> None:
    tokens = await register(client)
    for bad in (tokens["access_token"], "garbage", "a.b.c"):
        r = await client.post("/auth/refresh", json={"refresh_token": bad})
        assert r.status_code == 401


async def test_refresh_expired_token(client: httpx.AsyncClient, db: AsyncSession) -> None:
    tokens = await register(client)
    past = datetime.now(UTC) - timedelta(days=1)
    await db.execute(update(RefreshToken).values(expires_at=past))
    await db.commit()
    r = await client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert r.status_code == 401


async def test_logout_revokes_refresh_token(client: httpx.AsyncClient) -> None:
    tokens = await register(client)
    out = await client.post("/auth/logout", json={"refresh_token": tokens["refresh_token"]})
    assert out.status_code == 204
    r = await client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert r.status_code == 401
    # Logging out twice (or with junk) is fine.
    junk = await client.post("/auth/logout", json={"refresh_token": "junk"})
    assert junk.status_code == 204


async def test_algorithm_is_pinned(client: httpx.AsyncClient) -> None:
    tokens = await register(client)
    claims = jwt.decode(tokens["access_token"], options={"verify_signature": False})
    secret = "test-secret-that-is-long-enough-for-hs256-0123456789" * 2
    for forged in (jwt.encode(claims, secret, "HS512"), jwt.encode(claims, None, "none")):
        r = await client.get("/users/me", headers={"Authorization": f"Bearer {forged}"})
        assert r.status_code == 401


async def test_refresh_token_is_not_an_access_token(client: httpx.AsyncClient) -> None:
    tokens = await register(client)
    r = await client.get(
        "/users/me", headers={"Authorization": f"Bearer {tokens['refresh_token']}"}
    )
    assert r.status_code == 401


# --- password reset ----------------------------------------------------------------------


@pytest.fixture
def sent_emails(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str]]:
    sent: list[tuple[str, str]] = []

    async def fake_send(to: str, name: str, token: str) -> None:
        sent.append((to, token))

    monkeypatch.setattr(mail, "send_password_reset", fake_send)
    return sent


async def test_forgot_password_is_202_for_known_and_unknown(
    client: httpx.AsyncClient, sent_emails: list[tuple[str, str]]
) -> None:
    await register(client)
    known = await client.post("/auth/forgot-password", json={"email": ALICE})
    unknown = await client.post("/auth/forgot-password", json={"email": "nobody@example.com"})
    assert known.status_code == unknown.status_code == 202
    assert known.json() == unknown.json()
    assert [to for to, _ in sent_emails] == [ALICE]


async def test_reset_password_flow(
    client: httpx.AsyncClient, sent_emails: list[tuple[str, str]], db: AsyncSession
) -> None:
    tokens = await register(client)
    await client.post("/auth/forgot-password", json={"email": ALICE})
    token = sent_emails[0][1]

    row = await db.scalar(select(PasswordReset))
    assert row is not None and token not in row.token_hash  # only a hash is stored

    body = {"token": token, "new_password": "new-pass-123"}
    assert (await client.post("/auth/reset-password", json=body)).status_code == 202
    # single use
    assert (await client.post("/auth/reset-password", json=body)).status_code == 400
    # old sessions revoked, old password gone, new password works
    old = await client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert old.status_code == 401
    assert (await login(client, ALICE, PASSWORD)).status_code == 401
    assert (await login(client, ALICE, "new-pass-123")).status_code == 200


async def test_reset_token_expires(
    client: httpx.AsyncClient, sent_emails: list[tuple[str, str]], db: AsyncSession
) -> None:
    await register(client)
    await client.post("/auth/forgot-password", json={"email": ALICE})
    past = datetime.now(UTC) - timedelta(days=1)
    await db.execute(update(PasswordReset).values(expires_at=past))
    await db.commit()
    body = {"token": sent_emails[0][1], "new_password": "new-pass-123"}
    assert (await client.post("/auth/reset-password", json=body)).status_code == 400


async def test_reset_with_unknown_token(client: httpx.AsyncClient) -> None:
    body = {"token": uuid.uuid4().hex, "new_password": "new-pass-123"}
    assert (await client.post("/auth/reset-password", json=body)).status_code == 400
