"""Hybrid retrieval over the knowledge base (notes chunks or the question bank).

Pipeline (brief §8.4):
1. vector search: pgvector cosine distance, top 20
2. full-text search: Postgres tsvector, top 20
3. Reciprocal Rank Fusion (k=60) merges the two rankings
4. MMR (lambda=0.7) reorders for relevance *and* diversity
5. filters (topic, difficulty, role) are applied inside both SQL searches
6. per-user exclusion (questions asked in the last 7 days) runs AFTER the cache, so cached
   results never depend on, or leak, one user's history

`mode` exists so the evaluation script can compare each stage (vector / fts / hybrid /
hybrid_mmr); the app always uses `hybrid_mmr` unless eval shows otherwise.
"""

import math
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from sqlalchemy import ColumnElement, Text, and_, any_, func, literal, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import InterviewSession, KnowledgeChunk, PracticeAttempt, Question, Turn
from app.services import cache, llm

Kind = Literal["chunk", "question"]
Mode = Literal["vector", "fts", "hybrid", "hybrid_mmr"]

CANDIDATES = 20  # top-N from each search
RRF_K = 60
MMR_LAMBDA = 0.7
CACHE_TTL_SECONDS = 3600
# Chosen from eval/results (Phase 8): for the question bank, vector-only beat hybrid on Recall@5
# and MRR (short questions give full-text search little to match); notes keep hybrid + MMR.
QUESTION_MODE: Mode = "vector"
RECENT_DAYS = 7


@dataclass(frozen=True)
class Filters:
    topics: tuple[str, ...] = ()
    difficulty: str | None = None
    role: str | None = None  # question role tag, e.g. "sde"


@dataclass(frozen=True)
class Hit:
    id: str
    ref: str
    topic: str
    text: str
    score: float
    difficulty: str | None = None


@dataclass
class _Candidate:
    hit: Hit
    embedding: list[float]


# --- rank fusion and diversity (pure functions, unit-tested directly) ---------------------


def rrf(rankings: Sequence[Sequence[str]], k: int = RRF_K) -> dict[str, float]:
    """Reciprocal Rank Fusion: score(d) = sum over rankings of 1 / (k + rank), rank from 1.
    Rewards items that rank well in several lists without needing comparable raw scores."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking, start=1):
            scores[item] = scores.get(item, 0.0) + 1.0 / (k + rank)
    return scores


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def mmr_order(
    relevance: Mapping[str, float],
    embeddings: Mapping[str, Sequence[float]],
    lam: float = MMR_LAMBDA,
) -> list[str]:
    """Maximal Marginal Relevance: repeatedly pick the item maximising
    lam * relevance - (1 - lam) * (max similarity to anything already picked).
    Relevance is min-max normalised so it is on the same 0..1 scale as cosine similarity."""
    if not relevance:
        return []
    lo, hi = min(relevance.values()), max(relevance.values())
    norm = {d: (s - lo) / (hi - lo) if hi > lo else 1.0 for d, s in relevance.items()}
    remaining = set(relevance)
    picked: list[str] = []
    while remaining:

        def gain(d: str) -> float:
            redundancy = max((cosine(embeddings[d], embeddings[p]) for p in picked), default=0.0)
            return lam * norm[d] - (1 - lam) * redundancy

        best = max(sorted(remaining), key=gain)  # sorted() makes ties deterministic
        picked.append(best)
        remaining.remove(best)
    return picked


# --- SQL searches ----------------------------------------------------------------------


def _table(kind: Kind) -> Any:
    return KnowledgeChunk if kind == "chunk" else Question


def _filter_clauses(kind: Kind, filters: Filters) -> list[ColumnElement[bool]]:
    model = _table(kind)
    clauses: list[ColumnElement[bool]] = []
    if filters.topics:
        clauses.append(model.topic.in_(filters.topics))
    if kind == "question":
        if filters.difficulty:
            clauses.append(Question.difficulty == filters.difficulty)
        if filters.role:
            clauses.append(literal(filters.role) == any_(Question.role_tags))
    return clauses


def _columns(kind: Kind) -> list[Any]:
    if kind == "chunk":
        return [
            KnowledgeChunk.id,
            KnowledgeChunk.ref,
            KnowledgeChunk.topic,
            KnowledgeChunk.content.label("text"),
            KnowledgeChunk.embedding,
        ]
    return [
        Question.id,
        Question.ref,
        Question.topic,
        Question.text.label("text"),
        Question.embedding,
        Question.difficulty,
    ]


async def _vector_search(
    db: AsyncSession, kind: Kind, query_vec: list[float], filters: Filters
) -> list[Any]:
    model = _table(kind)
    distance = model.embedding.cosine_distance(query_vec)
    stmt = (
        select(*_columns(kind))
        .where(and_(True, *_filter_clauses(kind, filters)))
        .order_by(distance)
        .limit(CANDIDATES)
    )
    return list((await db.execute(stmt)).all())


async def _fts_search(db: AsyncSession, kind: Kind, query: str, filters: Filters) -> list[Any]:
    model = _table(kind)
    # plainto_tsquery ANDs every word, which rarely matches a whole natural-language
    # question; OR-ing the stemmed terms and ranking with ts_rank_cd works far better.
    tsquery = func.to_tsquery(
        "english", func.replace(func.plainto_tsquery("english", query).cast(Text), "&", "|")
    )
    rank = func.ts_rank_cd(model.tsv, tsquery)
    stmt = (
        select(*_columns(kind))
        .where(model.tsv.op("@@")(tsquery), *_filter_clauses(kind, filters))
        .order_by(rank.desc(), model.ref)
        .limit(CANDIDATES)
    )
    return list((await db.execute(stmt)).all())


def _to_candidate(row: Any, score: float) -> _Candidate:
    return _Candidate(
        hit=Hit(
            id=str(row.id),
            ref=row.ref,
            topic=row.topic,
            text=row.text,
            score=round(score, 6),
            difficulty=getattr(row, "difficulty", None),
        ),
        embedding=list(row.embedding),
    )


async def _rank(
    db: AsyncSession, kind: Kind, query: str, filters: Filters, mode: Mode
) -> list[Hit]:
    """Run the searches and return up to CANDIDATES hits in final order (cacheable)."""
    query_vec = (await llm.embed([query], feature="retrieve"))[0]
    vec_rows = [] if mode == "fts" else await _vector_search(db, kind, query_vec, filters)
    fts_rows = [] if mode == "vector" else await _fts_search(db, kind, query, filters)

    candidates: dict[str, _Candidate] = {}
    if mode == "vector":
        for r in vec_rows:
            candidates[str(r.id)] = _to_candidate(r, cosine(query_vec, r.embedding))
        return [c.hit for c in candidates.values()]
    if mode == "fts":
        n = len(fts_rows)
        return [_to_candidate(r, (n - i) / n).hit for i, r in enumerate(fts_rows)]

    fused = rrf([[str(r.id) for r in vec_rows], [str(r.id) for r in fts_rows]])
    for r in (*vec_rows, *fts_rows):
        candidates.setdefault(str(r.id), _to_candidate(r, fused[str(r.id)]))
    if mode == "hybrid":
        order = sorted(fused, key=lambda d: (-fused[d], candidates[d].hit.ref))
    else:
        order = mmr_order(fused, {d: c.embedding for d, c in candidates.items()})
    return [candidates[d].hit for d in order][:CANDIDATES]


# --- public API ------------------------------------------------------------------------


async def kb_version(db: AsyncSession) -> int:
    chunk_v = await db.scalar(select(func.max(KnowledgeChunk.kb_version)))
    question_v = await db.scalar(select(func.max(Question.kb_version)))
    return max(chunk_v or 0, question_v or 0)


async def recently_asked_question_ids(
    db: AsyncSession, user_id: uuid.UUID, days: int = RECENT_DAYS
) -> set[str]:
    """Question ids shown to this user in the last `days` days, in interviews or practice."""
    since = datetime.now(UTC) - timedelta(days=days)
    rows = await db.scalars(
        select(func.unnest(Turn.source_ids))
        .join(InterviewSession, Turn.session_id == InterviewSession.id)
        .where(InterviewSession.user_id == user_id, Turn.created_at >= since)
    )
    practised = await db.scalars(
        select(PracticeAttempt.question_id).where(
            PracticeAttempt.user_id == user_id, PracticeAttempt.created_at >= since
        )
    )
    return set(rows) | {str(q) for q in practised}


async def search(
    db: AsyncSession,
    query: str,
    *,
    kind: Kind,
    filters: Filters | None = None,
    k: int = 5,
    mode: Mode = "hybrid_mmr",
    exclude_ids: set[str] | None = None,
) -> list[Hit]:
    """Top-k hits for `query`. Results before exclusion are cached per kb_version."""
    filters = filters or Filters()
    version = await kb_version(db)
    key = cache.make_key("ret", version, kind, mode, query, asdict(filters))
    cached = await cache.get(key)
    if cached is not None:
        ranked = [Hit(**h) for h in cached]
    else:
        ranked = await _rank(db, kind, query, filters, mode)
        await cache.set(key, [asdict(h) for h in ranked], ttl_seconds=CACHE_TTL_SECONDS)
    excluded = exclude_ids or set()
    return [h for h in ranked if h.id not in excluded][:k]
