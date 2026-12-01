"""Resume vs job description: skill normalisation, match score and gap report.

score = 100 * (0.7 * weighted skill overlap + 0.3 * embedding similarity)

- Weighted overlap: required JD skills count 2, nice-to-have count 1.
- Embedding similarity: cosine of the resume and JD text embeddings, clipped to 0..1.
Results are stored in `matches` (one row per resume + JD pair) and cached as
`match:<resume_id>:<jd_id>` until either document is deleted.
"""

import re
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import JobDescription, Match, Resume
from app.services import cache, llm
from app.services.retriever import cosine

REQUIRED_WEIGHT = 2.0
NICE_WEIGHT = 1.0
OVERLAP_SHARE = 0.7
EMBED_TEXT_CHARS = 8000

# Common spellings -> one canonical name. Keys and values are already lower-case.
SYNONYMS: dict[str, str] = {
    "js": "javascript",
    "ecmascript": "javascript",
    "ts": "typescript",
    "node": "node.js",
    "nodejs": "node.js",
    "node js": "node.js",
    "react.js": "react",
    "reactjs": "react",
    "vue.js": "vue",
    "vuejs": "vue",
    "next": "next.js",
    "nextjs": "next.js",
    "py": "python",
    "python3": "python",
    "golang": "go",
    "c sharp": "c#",
    "csharp": "c#",
    "cpp": "c++",
    "k8s": "kubernetes",
    "postgres": "postgresql",
    "psql": "postgresql",
    "mongo": "mongodb",
    "ml": "machine learning",
    "dl": "deep learning",
    "ai": "artificial intelligence",
    "nlp": "natural language processing",
    "cv": "computer vision",
    "llms": "llm",
    "large language models": "llm",
    "large language model": "llm",
    "rest": "rest api",
    "restful": "rest api",
    "restful api": "rest api",
    "rest apis": "rest api",
    "aws cloud": "aws",
    "amazon web services": "aws",
    "gcp": "google cloud",
    "ci/cd": "ci cd",
    "cicd": "ci cd",
    "sklearn": "scikit-learn",
    "scikit learn": "scikit-learn",
    "tf": "tensorflow",
    "dsa": "data structures and algorithms",
    "data structures": "data structures and algorithms",
    "algorithms": "data structures and algorithms",
    "oops": "oop",
    "object oriented programming": "oop",
    "dbms": "databases",
    "sql databases": "sql",
    "power bi": "powerbi",
}

# Skills the fake parser recognises in free text (also a reasonable vocabulary for demos).
KNOWN_SKILLS: tuple[str, ...] = (
    "python", "java", "javascript", "typescript", "c++", "c#", "go", "rust", "sql",
    "postgresql", "mysql", "mongodb", "redis", "fastapi", "django", "flask", "node.js",
    "express", "react", "next.js", "vue", "html", "css", "tailwind", "docker", "kubernetes",
    "aws", "azure", "google cloud", "git", "linux", "rest api", "graphql", "ci cd",
    "machine learning", "deep learning", "natural language processing", "computer vision",
    "llm", "rag", "langchain", "langgraph", "pytorch", "tensorflow", "scikit-learn", "pandas",
    "numpy", "excel", "tableau", "powerbi", "statistics", "data structures and algorithms",
    "oop", "system design", "databases", "microservices", "kafka", "spark", "airflow",
)  # fmt: skip


def normalise_skill(skill: str) -> str:
    """Lower-case, trim, collapse spaces and map synonyms ("K8s" -> "kubernetes")."""
    s = re.sub(r"\s+", " ", skill.strip().lower()).strip(" .,;:")
    return SYNONYMS.get(s, s)


def normalise_all(skills: list[str]) -> list[str]:
    """Normalise and de-duplicate, keeping the first-seen order."""
    seen: dict[str, None] = {}
    for skill in skills:
        norm = normalise_skill(skill)
        if norm:
            seen.setdefault(norm, None)
    return list(seen)


@dataclass(frozen=True)
class MatchResult:
    score: int
    matched_skills: list[str]
    missing_skills: list[str]
    summary: str


def compute_match(
    resume_skills: list[str],
    required: list[str],
    nice_to_have: list[str],
    similarity: float,
) -> MatchResult:
    """Pure scoring function (no I/O), so the formula is easy to test and explain."""
    have = set(normalise_all(resume_skills))
    req = normalise_all(required)
    nice = [s for s in normalise_all(nice_to_have) if s not in req]

    total = REQUIRED_WEIGHT * len(req) + NICE_WEIGHT * len(nice)
    got = REQUIRED_WEIGHT * sum(s in have for s in req) + NICE_WEIGHT * sum(s in have for s in nice)
    sim = max(0.0, min(1.0, similarity))
    overlap = got / total if total else sim  # JD lists no skills: rely on text similarity
    score = round(100 * (OVERLAP_SHARE * overlap + (1 - OVERLAP_SHARE) * sim))

    matched = [s for s in [*req, *nice] if s in have]
    missing_req = [s for s in req if s not in have]
    missing_nice = [s for s in nice if s not in have]
    return MatchResult(
        score=max(0, min(100, score)),
        matched_skills=matched,
        missing_skills=missing_req + missing_nice,
        summary=_summary(matched, missing_req, missing_nice),
    )


def _summary(matched: list[str], missing_req: list[str], missing_nice: list[str]) -> str:
    def few(items: list[str]) -> str:
        return ", ".join(items[:4]) + (" and more" if len(items) > 4 else "")

    lines = [
        f"Strong overlap on {few(matched)}." if matched else "Little direct skill overlap yet.",
        f"Focus first on required skills you're missing: {few(missing_req)}."
        if missing_req
        else "You cover every required skill listed.",
        f"Nice to have: {few(missing_nice)}."
        if missing_nice
        else "Prepare to go deep on your projects that use these skills.",
    ]
    return "\n".join(lines)


# --- persistence + cache ---------------------------------------------------------------


def cache_key(resume_id: uuid.UUID, jd_id: uuid.UUID) -> str:
    return f"match:{resume_id}:{jd_id}"


def match_to_dict(match: Match) -> dict[str, Any]:
    return {
        "id": str(match.id),
        "resume_id": str(match.resume_id),
        "jd_id": str(match.jd_id),
        "score": match.score,
        "matched_skills": list(match.matched_skills),
        "missing_skills": list(match.missing_skills),
        "summary": match.summary,
        "created_at": match.created_at.isoformat(),
    }


async def get_or_create_match(
    db: AsyncSession, user_id: uuid.UUID, resume: Resume, jd: JobDescription
) -> dict[str, Any]:
    """Match for this pair: from the cache, else the DB, else computed and stored.

    The caller has already checked that the user owns both documents, and a pair can only
    belong to one user, so the cache entry never mixes users."""
    key = cache_key(resume.id, jd.id)
    cached = await cache.get(key)
    if cached is not None:
        return dict(cached)

    match = await db.scalar(select(Match).where(Match.resume_id == resume.id, Match.jd_id == jd.id))
    if match is None:
        resume_vec, jd_vec = await llm.embed(
            [resume.raw_text[:EMBED_TEXT_CHARS], jd.raw_text[:EMBED_TEXT_CHARS]],
            feature="match",
            user_id=user_id,
        )
        result = compute_match(
            resume_skills=list(resume.parsed.get("skills", [])),
            required=list(jd.parsed.get("required_skills", [])),
            nice_to_have=list(jd.parsed.get("nice_to_have_skills", [])),
            similarity=cosine(resume_vec, jd_vec),
        )
        match = Match(
            user_id=user_id,
            resume_id=resume.id,
            jd_id=jd.id,
            score=result.score,
            matched_skills=result.matched_skills,
            missing_skills=result.missing_skills,
            summary=result.summary,
        )
        db.add(match)
        await db.commit()
        await db.refresh(match)
    data = match_to_dict(match)
    await cache.set(key, data)  # no TTL: deleted when the resume or JD is deleted
    return data


async def forget_matches(
    db: AsyncSession, *, resume_id: uuid.UUID | None = None, jd_id: uuid.UUID | None = None
) -> None:
    """Drop cache entries for every match of a resume or JD that is about to be deleted."""
    stmt = select(Match.resume_id, Match.jd_id)
    if resume_id is not None:
        stmt = stmt.where(Match.resume_id == resume_id)
    if jd_id is not None:
        stmt = stmt.where(Match.jd_id == jd_id)
    for r_id, j_id in (await db.execute(stmt)).all():
        await cache.delete(cache_key(r_id, j_id))
