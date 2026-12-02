import json
from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import KnowledgeChunk, Question
from scripts.ingest import (
    KNOWLEDGE_DIR,
    chunk_note,
    estimate_tokens,
    ingest,
    load_chunks,
    load_questions,
)


def write_kb(root: Path, notes: dict[str, str], questions: list[dict[str, object]]) -> Path:
    (root / "notes").mkdir(parents=True, exist_ok=True)
    for name, text in notes.items():
        (root / "notes" / f"{name}.md").write_text(text, encoding="utf-8")
    (root / "questions.json").write_text(json.dumps(questions), encoding="utf-8")
    return root


NOTE = """# Operating Systems

## Deadlock

A deadlock happens when threads wait for each other forever.

## Paging

Virtual memory maps pages to frames.
"""

QUESTION: dict[str, object] = {
    "ref": "os-001",
    "topic": "os",
    "difficulty": "medium",
    "role_tags": ["sde"],
    "text": "What is a deadlock and how do you prevent it?",
    "key_points": ["circular wait"],
}


async def test_chunk_note_one_chunk_per_heading_with_context(tmp_path: Path) -> None:
    write_kb(tmp_path, {"os": NOTE}, [])
    chunks = chunk_note(tmp_path / "notes" / "os.md")
    assert [c.ref for c in chunks] == ["os/deadlock", "os/paging"]
    assert chunks[0].topic == "os"
    assert chunks[0].source == "os.md > Deadlock"
    assert chunks[0].content.startswith("Operating Systems - Deadlock\n\n")


async def test_long_section_is_split_at_paragraphs(tmp_path: Path) -> None:
    paragraph = " ".join(["word"] * 150)  # ~195 tokens each
    long_note = "# T\n\n## Big\n\n" + "\n\n".join([paragraph] * 4)
    write_kb(tmp_path, {"t": long_note}, [])
    chunks = chunk_note(tmp_path / "notes" / "t.md")
    assert [c.ref for c in chunks] == ["t/big-1", "t/big-2"]
    assert all(estimate_tokens(c.content) <= 500 for c in chunks)


async def test_invalid_question_is_rejected(tmp_path: Path) -> None:
    write_kb(tmp_path, {}, [{**QUESTION, "difficulty": "extreme"}])
    with pytest.raises(ValidationError):
        load_questions(tmp_path)


async def test_duplicate_refs_are_rejected(tmp_path: Path) -> None:
    write_kb(tmp_path, {"os": NOTE + "\n## Deadlock\n\nagain\n"}, [QUESTION, QUESTION])
    with pytest.raises(ValueError, match="chunk refs"):
        load_chunks(tmp_path)
    with pytest.raises(ValueError, match="question refs"):
        load_questions(tmp_path)


async def test_real_knowledge_base_is_consistent() -> None:
    """The shipped notes, questions and presets load and reference each other correctly."""
    chunks = load_chunks()
    questions = load_questions()
    topics = {c.topic for c in chunks}
    assert len(topics) == 10
    assert {q.topic for q in questions} <= topics
    assert all(estimate_tokens(c.content) <= 500 for c in chunks)

    presets = json.loads((KNOWLEDGE_DIR / "presets.json").read_text(encoding="utf-8"))
    assert len(presets) == 5
    for p in presets:
        assert sum(p["mix"].values()) == p["num_questions"], p["key"]
        assert len(p["difficulty_curve"]) == p["num_questions"], p["key"]
        assert set(p["topics"]) <= topics, p["key"]
        assert p["type"] in {"technical", "hr", "mixed", "deep_dive"}


async def count(db: AsyncSession, model: type[KnowledgeChunk] | type[Question]) -> int:
    return int(await db.scalar(select(func.count()).select_from(model)) or 0)


async def test_ingest_is_incremental(tmp_path: Path, db: AsyncSession) -> None:
    write_kb(tmp_path, {"os": NOTE}, [QUESTION])

    first = await ingest(db, tmp_path)
    assert (first.kb_version, first.chunks_embedded, first.questions_embedded) == (1, 2, 1)

    second = await ingest(db, tmp_path)
    assert (second.kb_version, second.chunks_embedded, second.questions_embedded) == (2, 0, 0)
    versions = set(await db.scalars(select(KnowledgeChunk.kb_version)))
    assert versions == {2}  # every row is stamped with the current version

    # edit one section, delete the other
    write_kb(tmp_path, {"os": "# Operating Systems\n\n## Deadlock\n\nChanged text.\n"}, [QUESTION])
    third = await ingest(db, tmp_path)
    assert (third.chunks_embedded, third.chunks_deleted) == (1, 1)
    assert await count(db, KnowledgeChunk) == 1
    content = await db.scalar(select(KnowledgeChunk.content))
    assert content is not None and "Changed text." in content


async def test_retrieval_eval_set_references_real_refs() -> None:
    eval_set = json.loads(
        (KNOWLEDGE_DIR.parent.parent / "eval" / "retrieval_set.json").read_text(encoding="utf-8")
    )
    chunk_refs = {c.ref for c in load_chunks()}
    question_refs = {q.ref for q in load_questions()}
    assert len(eval_set["queries"]) == 50
    for item in eval_set["queries"]:
        assert set(item["chunks"]) <= chunk_refs, item["query"]
        assert set(item["questions"]) <= question_refs, item["query"]


async def test_changing_embedding_model_re_embeds_everything(
    tmp_path: Path, db: AsyncSession, settings: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Regression: vectors from different embedding models must never be mixed."""
    write_kb(tmp_path, {"os": NOTE}, [QUESTION])
    await ingest(db, tmp_path)
    assert (await ingest(db, tmp_path)).chunks_embedded == 0
    monkeypatch.setattr(settings, "openai_embed_model", "another-embedding-model")
    monkeypatch.setattr(settings, "llm_provider", "openai")
    from app.services import llm

    async def fake_openai_embed(texts: list[str], **_: object) -> list[list[float]]:
        return [llm.fake_embedding(t) for t in texts]

    monkeypatch.setattr(llm, "embed", fake_openai_embed)
    report = await ingest(db, tmp_path)
    assert (report.chunks_embedded, report.questions_embedded) == (2, 1)
