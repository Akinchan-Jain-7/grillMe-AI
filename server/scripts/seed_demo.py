"""Create the admin user and a realistic demo account (resets the demo data each run).

Run from `server/` (PowerShell), after `scripts.ingest`:
    uv run python -m scripts.seed_demo
or inside Docker:
    docker compose exec server python -m scripts.seed_demo

- Admin: `ADMIN_EMAIL` / `ADMIN_PASSWORD` (skipped if ADMIN_PASSWORD is empty).
- Demo: `demo@grillme-ai.dev` / `DEMO_PASSWORD`, read-only account settings, its own daily
  interview limit, a sample resume + JD + match, 3 finished interviews with reports, and topic
  mastery so the dashboard looks real. Nothing here calls the AI provider (no cost).
"""

import asyncio
import sys
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db import get_sessionmaker
from app.models import (
    InterviewSession,
    JobDescription,
    Match,
    Question,
    Resume,
    TopicMastery,
    Turn,
    User,
)
from app.security import hash_password
from app.services import reports
from app.services.matcher import compute_match

DEMO_EMAIL = "demo@grillme-ai.dev"

RESUME_TEXT = """Riya Sharma - Final-year B.Tech CSE (AI)
Skills: Python, FastAPI, PostgreSQL, Docker, React, TypeScript, Git, Machine Learning, Redis
Projects:
- StudySync: a FastAPI + PostgreSQL study-group planner with Redis caching, 400 users
- ResumeRank: an ML model that ranks resumes against job descriptions (scikit-learn)
Experience:
- Backend intern at a fintech startup: built REST APIs and background jobs
Education:
- B.Tech in Computer Science (AI), 2026
"""
RESUME_PARSED: dict[str, Any] = {
    "skills": ["python", "fastapi", "postgresql", "docker", "react", "typescript", "git",
               "machine learning", "redis", "scikit-learn", "rest api"],
    "projects": [
        {"name": "StudySync", "stack": ["fastapi", "postgresql", "redis"],
         "summary": "Study-group planner with caching, used by 400 students."},
        {"name": "ResumeRank", "stack": ["python", "scikit-learn"],
         "summary": "ML model that ranks resumes against job descriptions."},
    ],
    "experience": [{"title": "Backend intern", "company": "Fintech startup",
                    "summary": "Built REST APIs and background jobs."}],
    "education": ["B.Tech in Computer Science (AI), 2026"],
}  # fmt: skip
JD_TEXT = """Software Engineer (SDE-1), Backend
Requirements: Python, FastAPI or Django, PostgreSQL, Docker, system design basics, REST APIs.
Nice to have: Kubernetes, Redis, AWS.
"""
JD_PARSED: dict[str, Any] = {
    "title": "Software Engineer (SDE-1), Backend",
    "company": "Acme Cloud",
    "required_skills": ["python", "fastapi", "postgresql", "docker", "system design", "rest api"],
    "nice_to_have_skills": ["kubernetes", "redis", "aws"],
}

# (days ago, type, role, [(topic, overall), ...]) - scores improve over time on purpose.
SESSIONS = [
    (
        9,
        "technical",
        "Software Engineer (SDE-1)",
        [("dsa", 4.8), ("dbms", 6.1), ("os", 4.2), ("cn", 5.5)],
    ),
    (
        5,
        "mixed",
        "Software Engineer (SDE-1)",
        [("dsa", 6.2), ("system-design", 5.1), ("projects", 7.4), ("hr-behavioural", 7.0)],
    ),
    (
        1,
        "technical",
        "Software Engineer (SDE-1)",
        [("dbms", 7.8), ("os", 6.6), ("dsa", 7.1), ("system-design", 6.4)],
    ),
]
MASTERY = {
    "dsa": (6.3, 3, 2.4, 3),
    "dbms": (7.2, 2, 2.6, 3),
    "os": (5.1, 2, 2.2, 1),
    "cn": (5.5, 1, 2.4, 1),
    "system-design": (5.8, 2, 2.3, 1),
    "hr-behavioural": (7.0, 1, 2.6, 1),
    "projects": (7.4, 1, 2.6, 1),
}  # topic: (score, attempts, ease, interval_days)


async def _question_for(db: AsyncSession, topic: str, used: set[uuid.UUID]) -> Question | None:
    return await db.scalar(
        select(Question)
        .where(Question.topic == topic, Question.id.not_in(used or {uuid.uuid4()}))
        .order_by(Question.ref)
        .limit(1)
    )


async def _seed_session(
    db: AsyncSession,
    user: User,
    resume: Resume,
    jd: JobDescription,
    spec: Any,
    used: set[uuid.UUID],
) -> None:
    days_ago, session_type, role, answers = spec
    when = datetime.now(UTC) - timedelta(days=days_ago)
    session = InterviewSession(
        user_id=user.id, resume_id=resume.id, jd_id=jd.id, type=session_type, role=role,
        difficulty="medium", num_questions=len(answers), status="finished", state={},
        created_at=when, finished_at=when + timedelta(minutes=25),
    )  # fmt: skip
    db.add(session)
    await db.flush()
    turn_topics: dict[str, str] = {}
    turns = []
    for index, (topic, overall) in enumerate(answers):
        question = await _question_for(db, topic, used) if topic != "projects" else None
        if question is not None:
            used.add(question.id)
        text = (
            question.text
            if question
            else "Why did you choose PostgreSQL over MongoDB for StudySync?"
        )
        points = (
            list(question.key_points) if question else ["requirements", "alternatives", "trade-off"]
        )
        crit = round(overall)
        turn = Turn(
            session_id=session.id,
            index=index,
            question=text,
            source_ids=[str(question.id)] if question else [],
            answer_text="(demo answer) I would start from the definition, then explain how "
            "it works, a trade-off, and an example from my StudySync project.",
            scores={
                "correctness": min(10, crit + 1), "depth": max(1, crit - 1), "clarity": crit,
                "structure": crit, "overall": overall, "citations": [],
            },
            feedback=f"Good start: you covered {points[0]}.\nGo deeper on {points[-1]} with an example.",  # noqa: E501
            ideal_answer="\n".join(f"- {p}" for p in points),
            created_at=when + timedelta(minutes=5 * index),
        )  # fmt: skip
        db.add(turn)
        turns.append(turn)
        turn_topics[str(index)] = topic
    session.state = {"phase": "finished", "turn_topics": turn_topics, "items": answers}
    report = reports.build_report(session, turns)
    session.report = report
    session.overall_score = report["overall_score"]


async def seed(db: AsyncSession) -> dict[str, str]:
    settings = get_settings()
    result: dict[str, str] = {}

    if settings.admin_password:
        admin = await db.scalar(select(User).where(User.email == settings.admin_email))
        if admin is None:
            admin = User(email=settings.admin_email, full_name="GrillMe Admin", password_hash="")
            db.add(admin)
        admin.password_hash = hash_password(settings.admin_password)
        admin.role = "admin"
        result["admin"] = settings.admin_email
    else:
        result["admin"] = "skipped (ADMIN_PASSWORD is empty)"

    # Reset the demo account: delete it (cascades all its data) and build it again.
    await db.execute(delete(User).where(User.email == DEMO_EMAIL))
    demo = User(
        email=DEMO_EMAIL,
        full_name="Demo Candidate",
        password_hash=hash_password(settings.demo_password),
        is_demo=True,
    )
    db.add(demo)
    await db.flush()
    resume = Resume(
        user_id=demo.id, file_name="riya-sharma-resume.pdf", raw_text=RESUME_TEXT,
        parsed=RESUME_PARSED,
    )  # fmt: skip
    jd = JobDescription(
        user_id=demo.id, title=JD_PARSED["title"], company=JD_PARSED["company"],
        raw_text=JD_TEXT, parsed=JD_PARSED,
    )  # fmt: skip
    db.add_all([resume, jd])
    await db.flush()
    match = compute_match(
        RESUME_PARSED["skills"],
        JD_PARSED["required_skills"],
        JD_PARSED["nice_to_have_skills"],
        similarity=0.62,  # fixed so seeding never needs the embeddings API
    )
    db.add(
        Match(
            user_id=demo.id, resume_id=resume.id, jd_id=jd.id, score=match.score,
            matched_skills=match.matched_skills, missing_skills=match.missing_skills,
            summary=match.summary,
        )
    )  # fmt: skip
    used: set[uuid.UUID] = set()
    for spec in SESSIONS:
        await _seed_session(db, demo, resume, jd, spec, used)
    now = datetime.now(UTC)
    for topic, (score, attempts, ease, interval) in MASTERY.items():
        db.add(
            TopicMastery(
                user_id=demo.id, topic=topic, score=score, attempts=attempts, ease=ease,
                interval_days=interval, due_at=now + timedelta(days=interval - 2),
            )
        )  # fmt: skip
    await db.commit()
    result["demo"] = DEMO_EMAIL
    return result


async def _main() -> None:
    async with get_sessionmaker()() as db:
        result = await seed(db)
    for key, value in result.items():
        print(f"{key}: {value}")


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.run(_main(), loop_factory=asyncio.SelectorEventLoop)
    else:
        asyncio.run(_main())
