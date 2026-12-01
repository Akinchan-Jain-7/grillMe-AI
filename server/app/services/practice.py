"""Spaced repetition for topics (simplified SM-2) and topic mastery updates.

Each (user, topic) row in `topic_mastery` has:
- score: running average of answer scores (0-10), for the dashboard
- ease: how quickly the review interval grows (SM-2 "easiness", never below 1.3)
- interval_days / due_at: when the topic should be practised again

Phase 6 adds the daily practice set on top of these numbers.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import TopicMastery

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
