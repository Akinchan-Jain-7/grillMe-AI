"""Spaced repetition for topics (simplified SM-2) and topic mastery updates.

Each (user, topic) row in `topic_mastery` has:
- score: running average of answer scores (0-10), for the dashboard
- ease: how quickly the review interval grows (SM-2 "easiness", never below 1.3)
- interval_days / due_at: when the topic should be practised again

The daily practice set: 5 bank questions from topics that are due (or weakest), never one
the user saw in the last 7 days. The set is cached per user until midnight IST so it stays
the same all day (`practice:<user_id>:<date IST>`).
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import PracticeAttempt, Question, TopicMastery
from app.services import cache, evaluator, retriever

MIN_EASE = 1.3
SCORE_SMOOTHING = 0.3  # weight of the newest answer in the running score


@dataclass(frozen=True)
class Schedule:
    ease: float
    interval_days: int


def sm2(quality: float, ease: float, interval_days: int, repetitions: int) -> Schedule:
    """One SM-2 step. `quality` is 0-5 (we map a 0-10 answer score to score / 2).

    - quality < 3: the topic was not recalled well, so review again tomorrow.
    - otherwise: intervals grow 1 day, 3 days, then previous interval x ease.
    - ease goes up for easy answers and down for hard ones (floor 1.3).
    """
    q = max(0.0, min(5.0, quality))
    new_ease = max(MIN_EASE, ease + 0.1 - (5 - q) * (0.08 + (5 - q) * 0.02))
    if q < 3:
        return Schedule(ease=new_ease, interval_days=1)
    if repetitions <= 1:
        interval = 1
    elif repetitions == 2:
        interval = 3
    else:
        interval = max(1, round(interval_days * new_ease))
    return Schedule(ease=round(new_ease, 3), interval_days=interval)


async def update_mastery(
    db: AsyncSession, user_id: uuid.UUID, topic: str, overall: float
) -> TopicMastery:
    """Record one scored answer for `topic` (the caller commits)."""
    row = await db.scalar(
        select(TopicMastery)
        .where(TopicMastery.user_id == user_id, TopicMastery.topic == topic)
        .with_for_update()
    )
    if row is None:
        row = TopicMastery(
            user_id=user_id, topic=topic, score=overall, attempts=0, ease=2.5, interval_days=0
        )
        db.add(row)
    else:
        row.score = round((1 - SCORE_SMOOTHING) * row.score + SCORE_SMOOTHING * overall, 2)
    row.attempts += 1
    schedule = sm2(overall / 2, row.ease, row.interval_days, row.attempts)
    row.ease = schedule.ease
    row.interval_days = schedule.interval_days
    row.due_at = datetime.now(UTC) + timedelta(days=schedule.interval_days)
    await db.flush()
    return row


# --- daily practice set ------------------------------------------------------------------

DAILY_SIZE = 5
IST = ZoneInfo("Asia/Kolkata")
DEFAULT_TOPICS = ["dsa", "dbms", "os", "cn", "oop", "system-design", "python"]


class PracticeError(Exception):
    def __init__(self, message: str, status: int) -> None:
        super().__init__(message)
        self.status = status


def today_ist() -> date:
    return datetime.now(IST).date()


def start_of_today_ist() -> datetime:
    return datetime.combine(today_ist(), datetime.min.time(), tzinfo=IST).astimezone(UTC)


def seconds_until_midnight_ist() -> int:
    tomorrow = start_of_today_ist() + timedelta(days=1)
    return max(60, int((tomorrow - datetime.now(UTC)).total_seconds()))


async def practice_topics(db: AsyncSession, user_id: uuid.UUID) -> list[str]:
    """Due topics first, then the weakest, then defaults the user hasn't tried yet."""
    now = datetime.now(UTC)
    rows = list(
        await db.scalars(
            select(TopicMastery).where(
                TopicMastery.user_id == user_id, TopicMastery.topic != "projects"
            )
        )
    )
    rows.sort(key=lambda r: (r.due_at > now, r.score))
    topics = [r.topic for r in rows]
    return topics + [t for t in DEFAULT_TOPICS if t not in topics]


async def _attempts_today(db: AsyncSession, user_id: uuid.UUID) -> dict[str, PracticeAttempt]:
    rows = await db.scalars(
        select(PracticeAttempt).where(
            PracticeAttempt.user_id == user_id,
            PracticeAttempt.created_at >= start_of_today_ist(),
        )
    )
    return {str(a.question_id): a for a in rows}


async def daily_question_ids(db: AsyncSession, user_id: uuid.UUID) -> list[str]:
    key = f"practice:{user_id}:{today_ist().isoformat()}"
    cached = await cache.get(key)
    if cached is not None:
        return list(cached)

    picked = list((await _attempts_today(db, user_id)).keys())[:DAILY_SIZE]
    exclude = await retriever.recently_asked_question_ids(db, user_id) | set(picked)
    topics = await practice_topics(db, user_id)
    for _round in range(DAILY_SIZE):
        for topic in topics:
            if len(picked) >= DAILY_SIZE:
                break
            hits = await retriever.search(
                db,
                f"{topic} interview question",
                kind="question",
                mode=retriever.QUESTION_MODE,
                filters=retriever.Filters(topics=(topic,)),
                k=1,
                exclude_ids=exclude,
            )
            if hits:
                picked.append(hits[0].id)
                exclude.add(hits[0].id)
        if len(picked) >= DAILY_SIZE:
            break
    await cache.set(key, picked, ttl_seconds=seconds_until_midnight_ist())
    return picked


def attempt_view(attempt: PracticeAttempt) -> dict[str, Any]:
    return {
        "overall": attempt.overall,
        "scores": {k: v for k, v in attempt.scores.items() if k != "citations"},
        "feedback": attempt.feedback.splitlines(),
        "ideal_answer": attempt.ideal_answer,
        "citations": list(attempt.scores.get("citations", [])),
    }


async def today(db: AsyncSession, user_id: uuid.UUID) -> list[dict[str, Any]]:
    ids = await daily_question_ids(db, user_id)
    attempts = await _attempts_today(db, user_id)
    questions = {
        str(q.id): q
        for q in await db.scalars(
            select(Question).where(Question.id.in_([uuid.UUID(i) for i in ids]))
        )
    }
    items = []
    for qid in ids:
        q = questions.get(qid)
        if q is None:  # removed by a re-ingest since the set was picked
            continue
        attempt = attempts.get(qid)
        items.append(
            {
                "question_id": qid,
                "topic": q.topic,
                "difficulty": q.difficulty,
                "text": q.text,
                "attempt": attempt_view(attempt) if attempt else None,
            }
        )
    return items


async def answer(
    db: AsyncSession, user_id: uuid.UUID, question_id: uuid.UUID, text: str
) -> PracticeAttempt:
    if str(question_id) not in await daily_question_ids(db, user_id):
        raise PracticeError("That question isn't in today's practice set", 404)
    if str(question_id) in await _attempts_today(db, user_id):
        raise PracticeError("You already answered this one today", 409)
    question = await db.get(Question, question_id)
    if question is None:
        raise PracticeError("That question no longer exists", 404)
    notes = await retriever.search(
        db,
        question.text,
        kind="chunk",
        filters=retriever.Filters(topics=(question.topic,)),
        k=2,
    )
    result = await evaluator.evaluate(
        question=question.text,
        answer=text,
        kind="hr" if question.topic == "hr-behavioural" else "technical",
        topic=question.topic,
        key_points=list(question.key_points),
        sources=[evaluator.Source(ref=h.ref, text=h.text) for h in notes],
        used_hint=False,
        user_id=user_id,
    )
    attempt = PracticeAttempt(
        user_id=user_id,
        question_id=question.id,
        topic=question.topic,
        answer_text=text,
        scores={**result.scores, "citations": result.citations},
        overall=result.overall,
        feedback="\n".join(result.feedback),
        ideal_answer=result.ideal_answer,
    )
    db.add(attempt)
    await update_mastery(db, user_id, question.topic, result.overall)
    await db.commit()
    return attempt
