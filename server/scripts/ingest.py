"""Load the knowledge base (notes + question bank) into Postgres with embeddings.

Run from `server/` (PowerShell):  uv run python -m scripts.ingest

- Notes (`knowledge/notes/*.md`) are split by `## ` heading into chunks of roughly 300-500
  tokens; an over-long section is split further at paragraph boundaries.
- Every chunk/question has a stable `ref` and a content hash. Re-running only embeds rows
  whose content changed, deletes rows that disappeared, and stamps everything with a new
  `kb_version` (which also invalidates retrieval caches, since keys include the version).
"""

import asyncio
import hashlib
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db import get_sessionmaker
from app.models import KnowledgeChunk, Question
from app.services import llm

KNOWLEDGE_DIR = Path(__file__).resolve().parent.parent / "knowledge"
MAX_CHUNK_TOKENS = 500
TARGET_SPLIT_TOKENS = 400
EMBED_BATCH = 64


@dataclass(frozen=True)
class Chunk:
    ref: str
    topic: str
    source: str
    content: str


class QuestionIn(BaseModel):
    ref: str = Field(pattern=r"^[a-z0-9-]+$", max_length=40)
    topic: str
    difficulty: Literal["easy", "medium", "hard"]
    role_tags: list[str]
    text: str = Field(min_length=10)
    key_points: list[str] = Field(min_length=1)


@dataclass
class IngestReport:
    kb_version: int
    chunks_total: int
    chunks_embedded: int
    chunks_deleted: int
    questions_total: int
    questions_embedded: int
    questions_deleted: int


def estimate_tokens(text: str) -> int:
    """~1.3 tokens per English word: close enough for sizing chunks, no tokenizer needed."""
    return round(len(text.split()) * 1.3)


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def content_hash(*parts: object) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()


def _split_long(body: str) -> list[str]:
    """Greedily pack paragraphs into parts of about TARGET_SPLIT_TOKENS."""
    parts: list[str] = []
    current: list[str] = []
    for para in [p.strip() for p in body.split("\n\n") if p.strip()]:
        if current and estimate_tokens("\n\n".join([*current, para])) > TARGET_SPLIT_TOKENS:
            parts.append("\n\n".join(current))
            current = []
        current.append(para)
    if current:
        parts.append("\n\n".join(current))
    return parts


def chunk_note(path: Path) -> list[Chunk]:
    """One chunk per `## ` section. The chunk text starts with "<Title> - <Heading>" so both
    keyword and vector search see the context of the section."""
    text = path.read_text(encoding="utf-8")
    title_match = re.search(r"^# (.+)$", text, flags=re.MULTILINE)
    title = title_match.group(1).strip() if title_match else path.stem
    topic = path.stem
    chunks: list[Chunk] = []
    for section in re.split(r"^## ", text, flags=re.MULTILINE)[1:]:
        heading, _, body = section.partition("\n")
        heading, body = heading.strip(), body.strip()
        if not body:
            continue
        pieces = _split_long(body) if estimate_tokens(body) > MAX_CHUNK_TOKENS else [body]
        for i, piece in enumerate(pieces, start=1):
            suffix = f"-{i}" if len(pieces) > 1 else ""
            chunks.append(
                Chunk(
                    ref=f"{topic}/{slugify(heading)}{suffix}",
                    topic=topic,
                    source=f"{path.name} > {heading}",
                    content=f"{title} - {heading}\n\n{piece}",
                )
            )
    return chunks


def load_chunks(knowledge_dir: Path = KNOWLEDGE_DIR) -> list[Chunk]:
    chunks = [
        c for path in sorted((knowledge_dir / "notes").glob("*.md")) for c in chunk_note(path)
    ]
    refs = [c.ref for c in chunks]
    if len(refs) != len(set(refs)):
        raise ValueError("duplicate chunk refs: two sections share a heading in one note")
    return chunks


def load_questions(knowledge_dir: Path = KNOWLEDGE_DIR) -> list[QuestionIn]:
    raw = json.loads((knowledge_dir / "questions.json").read_text(encoding="utf-8"))
    questions = [QuestionIn.model_validate(q) for q in raw]
    refs = [q.ref for q in questions]
    if len(refs) != len(set(refs)):
        raise ValueError("duplicate question refs in questions.json")
    return questions


async def _embed_batched(texts: list[str]) -> list[list[float]]:
    vectors: list[list[float]] = []
    for start in range(0, len(texts), EMBED_BATCH):
        vectors += await llm.embed(texts[start : start + EMBED_BATCH], feature="ingest")
    return vectors


async def current_kb_version(db: AsyncSession) -> int:
    chunk_v = await db.scalar(select(func.max(KnowledgeChunk.kb_version)))
    question_v = await db.scalar(select(func.max(Question.kb_version)))
    return max(chunk_v or 0, question_v or 0)


async def _sync_table(
    db: AsyncSession,
    model: type[KnowledgeChunk] | type[Question],
    rows: list[dict[str, Any]],
    embed_field: str,
    version: int,
) -> tuple[int, int]:
    """Upsert `rows` (dicts with ref + content_hash + columns). Returns (embedded, deleted)."""
    result = await db.execute(select(model.ref, model.content_hash))
    existing = {ref: digest for ref, digest in result.all()}
    changed = [r for r in rows if existing.get(r["ref"]) != r["content_hash"]]
    vectors = await _embed_batched([r[embed_field] for r in changed])
    if changed:
        stmt = insert(model).values(
            [
                {**r, "embedding": v, "kb_version": version}
                for r, v in zip(changed, vectors, strict=True)
            ]
        )
        update_cols = {c: stmt.excluded[c] for c in (*changed[0].keys(), "embedding", "kb_version")}
        await db.execute(stmt.on_conflict_do_update(index_elements=["ref"], set_=update_cols))
    unchanged = [r["ref"] for r in rows if existing.get(r["ref"]) == r["content_hash"]]
    if unchanged:
        await db.execute(update(model).where(model.ref.in_(unchanged)).values(kb_version=version))
    removed = set(existing) - {r["ref"] for r in rows}
    if removed:
        await db.execute(delete(model).where(model.ref.in_(removed)))
    return len(changed), len(removed)


async def ingest(db: AsyncSession, knowledge_dir: Path = KNOWLEDGE_DIR) -> IngestReport:
    chunks = load_chunks(knowledge_dir)
    questions = load_questions(knowledge_dir)
    version = await current_kb_version(db) + 1
    # The embedding model is part of the hash, so switching provider/model re-embeds everything
    # (otherwise vectors from different models would be mixed in one index).
    settings = get_settings()
    model = "fake" if settings.llm_provider == "fake" else settings.openai_embed_model

    chunk_rows = [
        {**asdict(c), "content_hash": content_hash(model, c.topic, c.source, c.content)}
        for c in chunks
    ]
    question_rows = [
        {**q.model_dump(), "content_hash": content_hash(model, q.model_dump())} for q in questions
    ]
    c_embedded, c_deleted = await _sync_table(db, KnowledgeChunk, chunk_rows, "content", version)
    q_embedded, q_deleted = await _sync_table(db, Question, question_rows, "text", version)
    await db.commit()
    return IngestReport(
        kb_version=version,
        chunks_total=len(chunks),
        chunks_embedded=c_embedded,
        chunks_deleted=c_deleted,
        questions_total=len(questions),
        questions_embedded=q_embedded,
        questions_deleted=q_deleted,
    )


async def _main() -> None:
    async with get_sessionmaker()() as db:
        report = await ingest(db)
    print(json.dumps(asdict(report), indent=2))


if __name__ == "__main__":
    if sys.platform == "win32":  # psycopg async needs a selector loop on Windows
        asyncio.run(_main(), loop_factory=asyncio.SelectorEventLoop)
    else:
        asyncio.run(_main())
