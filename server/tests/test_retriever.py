import json
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import InterviewSession, Turn, User
from app.services import cache, retriever
from app.services.retriever import Filters, cosine, mmr_order, rrf, search
from scripts.ingest import ingest

# --- pure functions ----------------------------------------------------------------------


async def test_rrf_rewards_agreement() -> None:
    scores = rrf([["a", "b", "c"], ["b", "a", "d"]], k=60)
    assert scores["a"] == pytest.approx(1 / 61 + 1 / 62)
    assert scores["b"] == scores["a"]  # first+second in either order
    assert scores["c"] == pytest.approx(1 / 63)
    assert max(scores, key=lambda d: scores[d]) in {"a", "b"}
    assert scores["d"] < scores["a"]


async def test_cosine() -> None:
    assert cosine([1, 0], [1, 0]) == pytest.approx(1.0)
    assert cosine([1, 0], [0, 1]) == pytest.approx(0.0)
    assert cosine([0, 0], [1, 1]) == 0.0


async def test_mmr_demotes_near_duplicates() -> None:
    relevance = {"a": 1.0, "a_copy": 0.95, "b": 0.9, "c": 0.1}
    embeddings = {"a": [1.0, 0.0], "a_copy": [0.99, 0.01], "b": [0.0, 1.0], "c": [0.7, 0.7]}
    # b is slightly less relevant than a_copy, but a_copy adds nothing new after a
    assert mmr_order(relevance, embeddings, lam=0.7) == ["a", "b", "a_copy", "c"]
    # with lambda = 1 it is plain relevance order
    assert mmr_order(relevance, embeddings, lam=1.0) == ["a", "a_copy", "b", "c"]
    assert mmr_order({}, {}) == []


# --- search over a small known knowledge base ----------------------------------------------

NOTES = {
    "os": (
        "# Operating Systems\n\n"
        "## Deadlock\n\nDeadlock: circular wait, hold and wait, lock ordering.\n\n"
        "## Paging\n\nPaging maps virtual pages to physical frames; page faults load pages.\n"
    ),
    "dbms": (
        "# DBMS\n\n"
        "## Indexes\n\nA B-tree index speeds up equality and range queries.\n\n"
        "## Locking\n\nRow locks with SELECT FOR UPDATE prevent lost updates; deadlock possible.\n"
    ),
}
QUESTIONS = [
    {"ref": "os-1", "topic": "os", "difficulty": "medium", "role_tags": ["sde"],
     "text": "What is a deadlock and how can lock ordering prevent it?", "key_points": ["x"]},
    {"ref": "os-2", "topic": "os", "difficulty": "easy", "role_tags": ["service"],
     "text": "Explain paging and page faults.", "key_points": ["x"]},
    {"ref": "db-1", "topic": "dbms", "difficulty": "hard", "role_tags": ["sde"],
     "text": "How can two transactions deadlock on row locks?", "key_points": ["x"]},
]  # fmt: skip


@pytest.fixture
async def kb(tmp_path: Path, db: AsyncSession) -> AsyncSession:
    (tmp_path / "notes").mkdir()
    for name, text in NOTES.items():
        (tmp_path / "notes" / f"{name}.md").write_text(text, encoding="utf-8")
    (tmp_path / "questions.json").write_text(json.dumps(QUESTIONS), encoding="utf-8")
    await ingest(db, tmp_path)
    return db


async def test_hybrid_finds_the_right_chunk(kb: AsyncSession) -> None:
    hits = await search(kb, "deadlock circular wait lock ordering", kind="chunk", k=3)
    assert hits[0].ref == "os/deadlock"
    assert hits[0].topic == "os"
    assert {h.ref for h in hits} <= {"os/deadlock", "dbms/locking", "os/paging", "dbms/indexes"}


@pytest.mark.parametrize("mode", ["vector", "fts", "hybrid", "hybrid_mmr"])
async def test_every_mode_ranks_the_obvious_match_first(kb: AsyncSession, mode: str) -> None:
    hits = await search(kb, "paging page faults frames", kind="chunk", k=2, mode=mode)  # type: ignore[arg-type]
    assert hits[0].ref == "os/paging"


async def test_filters_topic_difficulty_role(kb: AsyncSession) -> None:
    q = "deadlock"
    by_topic = await search(kb, q, kind="question", filters=Filters(topics=("dbms",)))
    assert [h.ref for h in by_topic] == ["db-1"]
    by_diff = await search(kb, q, kind="question", filters=Filters(difficulty="easy"))
    assert [h.ref for h in by_diff] == ["os-2"]  # the only easy question
    by_role = await search(kb, q, kind="question", filters=Filters(role="service"))
    assert [h.ref for h in by_role] == ["os-2"]


async def test_exclusion_is_applied_after_the_cache(kb: AsyncSession) -> None:
    first = await search(kb, "deadlock", kind="question", k=3)
    assert first[0].ref in {"os-1", "db-1"}
    hits_before = cache.stats["hits"]

    excluded = await search(kb, "deadlock", kind="question", k=3, exclude_ids={first[0].id})
    assert cache.stats["hits"] == hits_before + 1  # served from cache
    assert first[0].id not in {h.id for h in excluded}
    # the cached list itself was not modified by one user's exclusion
    again = await search(kb, "deadlock", kind="question", k=3)
    assert again[0].id == first[0].id


async def test_reingest_bumps_version_and_invalidates_cache(
    kb: AsyncSession, tmp_path: Path
) -> None:
    v1 = await retriever.kb_version(kb)
    await search(kb, "paging", kind="chunk")
    misses = cache.stats["misses"]
    await ingest(kb, tmp_path)
    assert await retriever.kb_version(kb) == v1 + 1
    await search(kb, "paging", kind="chunk")
    assert cache.stats["misses"] > misses  # new version -> new key -> recomputed


async def test_recently_asked_question_ids(db: AsyncSession) -> None:
    user = User(email="u@example.com", full_name="U", password_hash="x")
    db.add(user)
    await db.flush()
    session = InterviewSession(
        user_id=user.id, type="technical", role="SDE", difficulty="medium", num_questions=2
    )
    db.add(session)
    await db.flush()
    recent, old = str(uuid.uuid4()), str(uuid.uuid4())
    db.add(Turn(session_id=session.id, index=0, question="q1", source_ids=[recent]))
    db.add(
        Turn(
            session_id=session.id,
            index=1,
            question="q2",
            source_ids=[old],
            created_at=datetime.now(UTC) - timedelta(days=8),
        )
    )
    await db.commit()
    assert await retriever.recently_asked_question_ids(db, user.id) == {recent}
    assert await retriever.recently_asked_question_ids(db, uuid.uuid4()) == set()
