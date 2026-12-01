"""API tests for resumes, jobs and matches."""

import httpx
import pytest

from app.services import cache
from tests.conftest import bearer, register
from tests.samples import JD_TEXT, make_docx, make_pdf

PDF = "application/pdf"


async def upload(
    client: httpx.AsyncClient, headers: dict[str, str], data: bytes, name: str = "cv.pdf"
) -> httpx.Response:
    return await client.post("/resumes", headers=headers, files={"file": (name, data, PDF)})


async def test_upload_list_get_delete_resume(client: httpx.AsyncClient) -> None:
    h = bearer(await register(client))
    r = await upload(client, h, make_pdf())
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["file_name"] == "cv.pdf"
    assert "fastapi" in body["parsed"]["skills"]
    assert "CampusCart" in body["raw_text"]

    docx_upload = await upload(client, h, make_docx(), "cv.docx")
    assert docx_upload.status_code == 201

    listing = await client.get("/resumes", headers=h, params={"limit": 1})
    page = listing.json()
    assert (page["total"], page["limit"], page["offset"], len(page["items"])) == (2, 1, 0, 1)
    assert page["items"][0]["file_name"] == "cv.docx"  # newest first
    assert "raw_text" not in page["items"][0]  # lists stay small

    rid = body["id"]
    assert (await client.get(f"/resumes/{rid}", headers=h)).status_code == 200
    assert (await client.delete(f"/resumes/{rid}", headers=h)).status_code == 204
    assert (await client.get(f"/resumes/{rid}", headers=h)).status_code == 404


async def test_upload_rejects_fake_pdf_and_oversize(
    client: httpx.AsyncClient, settings: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    h = bearer(await register(client))
    renamed = await upload(client, h, b"I am a text file" * 10, "resume.pdf")
    assert renamed.status_code == 415

    monkeypatch.setattr(settings, "max_resume_mb", 1)
    big = await upload(client, h, b"%PDF-" + b"0" * (1024 * 1024 + 10))
    assert big.status_code == 413


async def test_pagination_validation(client: httpx.AsyncClient) -> None:
    h = bearer(await register(client))
    assert (await client.get("/resumes", headers=h, params={"limit": 101})).status_code == 422
    assert (await client.get("/jobs", headers=h, params={"offset": -1})).status_code == 422


async def test_create_job_and_validation(client: httpx.AsyncClient) -> None:
    h = bearer(await register(client))
    r = await client.post("/jobs", headers=h, json={"text": JD_TEXT, "company": "Acme"})
    assert r.status_code == 201
    job = r.json()
    assert job["title"] == "Backend Engineer (SDE-1)" and job["company"] == "Acme"
    assert "kubernetes" in job["parsed"]["required_skills"]

    too_long = await client.post("/jobs", headers=h, json={"text": "x" * 15_001})
    too_short = await client.post("/jobs", headers=h, json={"text": "short"})
    assert too_long.status_code == too_short.status_code == 422

    listing = (await client.get("/jobs", headers=h)).json()
    assert listing["total"] == 1
    assert (await client.delete(f"/jobs/{job['id']}", headers=h)).status_code == 204


async def test_match_is_sensible_cached_and_idempotent(client: httpx.AsyncClient) -> None:
    h = bearer(await register(client))
    resume = (await upload(client, h, make_pdf())).json()
    job = (await client.post("/jobs", headers=h, json={"text": JD_TEXT})).json()
    body = {"resume_id": resume["id"], "jd_id": job["id"]}

    first = await client.post("/matches", headers=h, json=body)
    assert first.status_code == 200, first.text
    match = first.json()
    assert 0 <= match["score"] <= 100
    assert {"python", "fastapi", "postgresql", "docker"} <= set(match["matched_skills"])
    assert "kubernetes" in match["missing_skills"]
    assert len(match["summary"].splitlines()) == 3

    hits = cache.stats["hits"]
    again = await client.post("/matches", headers=h, json=body)
    assert again.json() == match
    assert cache.stats["hits"] == hits + 1

    fetched = await client.get(f"/matches/{match['id']}", headers=h)
    assert fetched.json() == match

    # deleting the resume removes the match and its cache entry
    await client.delete(f"/resumes/{resume['id']}", headers=h)
    assert await cache.get(f"match:{resume['id']}:{job['id']}") is None
    assert (await client.get(f"/matches/{match['id']}", headers=h)).status_code == 404


async def test_cannot_match_other_users_documents(client: httpx.AsyncClient) -> None:
    alice = bearer(await register(client))
    bob = bearer(await register(client, "bob@example.com", "Bob"))
    resume = (await upload(client, alice, make_pdf())).json()
    job = (await client.post("/jobs", headers=bob, json={"text": JD_TEXT})).json()
    r = await client.post(
        "/matches", headers=bob, json={"resume_id": resume["id"], "jd_id": job["id"]}
    )
    assert r.status_code == 404
