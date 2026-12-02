import httpx
from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Resume, UsageLog, User
from tests.conftest import PASSWORD, bearer, register


async def test_get_and_update_me(client: httpx.AsyncClient) -> None:
    h = bearer(await register(client))
    r = await client.patch("/users/me", headers=h, json={"full_name": "  Alice B  "})
    assert r.status_code == 200
    assert r.json()["full_name"] == "Alice B"
    unknown_field = await client.patch("/users/me", headers=h, json={"email": "x@y.z"})
    assert unknown_field.status_code == 422


async def test_change_password(client: httpx.AsyncClient) -> None:
    tokens = await register(client)
    h = bearer(tokens)
    wrong = await client.post(
        "/users/me/password",
        headers=h,
        json={"current_password": "nope", "new_password": "a" * 10},
    )
    assert wrong.status_code == 400
    ok = await client.post(
        "/users/me/password",
        headers=h,
        json={"current_password": PASSWORD, "new_password": "brand-new-pass"},
    )
    assert ok.status_code == 204
    # refresh tokens revoked; new password works
    r = await client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert r.status_code == 401
    login = await client.post(
        "/auth/login", json={"email": "alice@example.com", "password": "brand-new-pass"}
    )
    assert login.status_code == 200


async def test_export_contains_only_my_data(client: httpx.AsyncClient, db: AsyncSession) -> None:
    alice = bearer(await register(client))
    await register(client, email="bob@example.com", name="Bob")
    for email, name in (("alice@example.com", "a.pdf"), ("bob@example.com", "b.pdf")):
        await db.execute(
            text(
                "INSERT INTO resumes (user_id, file_name, raw_text) "
                "SELECT id, :n, 'text' FROM users WHERE email = :e"
            ),
            {"n": name, "e": email},
        )
    await db.commit()

    r = await client.get("/users/me/export", headers=alice)
    assert r.status_code == 200
    body = r.json()
    assert body["user"]["email"] == "alice@example.com"
    assert [x["file_name"] for x in body["data"]["resumes"]] == ["a.pdf"]
    assert "password_hash" not in r.text


async def test_delete_me_cascades(client: httpx.AsyncClient, db: AsyncSession) -> None:
    h = bearer(await register(client))
    user = await db.scalar(select(User))
    assert user is not None
    db.add(Resume(user_id=user.id, file_name="a.pdf", raw_text="x"))
    db.add(UsageLog(user_id=user.id, feature="test", model="fake"))
    await db.commit()

    assert (await client.delete("/users/me", headers=h)).status_code == 204
    db.expunge_all()
    assert await db.scalar(select(func.count()).select_from(User)) == 0
    assert await db.scalar(select(func.count()).select_from(Resume)) == 0
    # usage stats are kept for cost reporting, but no longer linked to anyone
    log = await db.scalar(select(UsageLog))
    assert log is not None and log.user_id is None
    assert (await client.get("/users/me", headers=h)).status_code == 401


async def test_demo_user_is_read_only(client: httpx.AsyncClient, db: AsyncSession) -> None:
    h = bearer(await register(client))
    await db.execute(update(User).values(is_demo=True))
    await db.commit()
    assert (await client.patch("/users/me", headers=h, json={"full_name": "X"})).status_code == 403
    assert (await client.delete("/users/me", headers=h)).status_code == 403


async def test_export_includes_every_user_owned_table(
    client: httpx.AsyncClient, db: AsyncSession
) -> None:
    """Regression: practice answers were missing from the export. Every table with a
    user_id column (except auth/usage bookkeeping) must appear in the export."""
    from app.db import Base

    h = bearer(await register(client))
    body = (await client.get("/users/me/export", headers=h)).json()
    bookkeeping = {"refresh_tokens", "password_resets", "usage_logs"}
    owned = {
        t.name
        for t in Base.metadata.sorted_tables
        if "user_id" in t.c and t.name not in bookkeeping
    }
    assert owned <= set(body["data"])
