"""End-of-interview report, the user's dashboard numbers and the admin usage stats."""

import uuid
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import InterviewSession, PracticeAttempt, TopicMastery, Turn, UsageLog, User

IST = ZoneInfo("Asia/Kolkata")

STRONG = 7.0
WEAK = 5.0

TOPIC_NAMES = {
    "dsa": "Data structures & algorithms",
    "dbms": "Databases",
    "os": "Operating systems",
    "cn": "Computer networks",
    "oop": "Object-oriented programming",
    "python": "Python",
    "javascript-web": "JavaScript & web",
    "ml-basics": "Machine learning",
    "system-design": "System design",
    "hr-behavioural": "Behavioural (STAR)",
    "projects": "Your projects",
}


def build_report(session: InterviewSession, turns: list[Turn]) -> dict[str, Any]:
    """Summarise every answered (or skipped) turn. Unanswered turns are left out."""
    done = [t for t in sorted(turns, key=lambda t: t.index) if t.scores is not None]
    topic_of = {int(k): v for k, v in session.state.get("turn_topics", {}).items()}

    per_question = []
    by_topic: dict[str, list[float]] = defaultdict(list)
    for t in done:
        scores = t.scores or {}
        overall = float(scores.get("overall", 0.0))
        topic = topic_of.get(t.index, "general")
        by_topic[topic].append(overall)
        per_question.append(
            {
                "turn_id": str(t.id),
                "index": t.index,
                "question": t.question,
                "is_followup": bool(t.is_followup),
                "topic": topic,
                "answer": t.answer_text,
                # bool(): rows not flushed yet still have None (server-side defaults)
                "skipped": bool(t.skipped),
                "used_hint": bool(t.used_hint),
                "overall": overall,
                "scores": {k: v for k, v in scores.items() if k != "overall"},
                "feedback": t.feedback,
                "ideal_answer": t.ideal_answer,
                "citations": list(scores.get("citations", [])),
            }
        )

    per_topic = {topic: round(sum(v) / len(v), 1) for topic, v in by_topic.items()}
    overall = (
        round(sum(q["overall"] for q in per_question) / len(per_question), 1)
        if per_question
        else 0.0
    )
    strengths = sorted(
        (t for t, s in per_topic.items() if s >= STRONG), key=lambda t: -per_topic[t]
    )
    weak = sorted((t for t, s in per_topic.items() if s < WEAK), key=lambda t: per_topic[t])
    return {
        "overall_score": overall,
        "answered": sum(not q["skipped"] for q in per_question),
        "skipped": sum(q["skipped"] for q in per_question),
        "per_question": per_question,
        "per_topic": per_topic,
        "strengths": strengths,
        "weak_topics": weak,
        "next_steps": _next_steps(weak, per_question),
    }


def _next_steps(weak: list[str], per_question: list[dict[str, Any]]) -> list[str]:
    steps = [
        f"Revise {TOPIC_NAMES.get(t, t)}, then practise it in Practice mode." for t in weak[:3]
    ]
    if any(q["used_hint"] for q in per_question):
        steps.append("Retry the questions where you used a hint, this time without it.")
    if any(q["skipped"] for q in per_question):
        steps.append("Read the ideal-answer outlines for the questions you skipped.")
    if not steps:
        steps.append("Great session. Try a harder difficulty or the project deep-dive next.")
    return steps


# --- dashboard and admin aggregates ---------------------------------------------------------


async def dashboard(db: AsyncSession, user_id: uuid.UUID) -> dict[str, Any]:
    """Score trend (last 20 finished interviews), mastery by topic, this week, streak."""
    finished = list(
        await db.scalars(
            select(InterviewSession)
            .where(InterviewSession.user_id == user_id, InterviewSession.status == "finished")
            .order_by(InterviewSession.finished_at.desc())
            .limit(20)
        )
    )
    trend = [
        {
            "session_id": str(s.id),
            "date": (s.finished_at or s.created_at).isoformat(),
            "score": s.overall_score or 0.0,
            "type": s.type,
        }
        for s in reversed(finished)
    ]
    mastery = [
        {
            "topic": m.topic,
            "score": round(m.score, 1),
            "attempts": m.attempts,
            "due_at": m.due_at.isoformat(),
        }
        for m in await db.scalars(
            select(TopicMastery).where(TopicMastery.user_id == user_id).order_by(TopicMastery.score)
        )
    ]
    week_start = datetime.now(UTC) - timedelta(days=7)
    sessions_this_week = await db.scalar(
        select(func.count())
        .select_from(InterviewSession)
        .where(InterviewSession.user_id == user_id, InterviewSession.created_at >= week_start)
    )
    recent = list(
        await db.scalars(
            select(InterviewSession)
            .where(InterviewSession.user_id == user_id)
            .order_by(InterviewSession.created_at.desc())
            .limit(5)
        )
    )
    return {
        "score_trend": trend,
        "mastery": mastery,
        "sessions_this_week": int(sessions_this_week or 0),
        "streak_days": await streak_days(db, user_id),
        "recent": recent,
    }


async def streak_days(db: AsyncSession, user_id: uuid.UUID) -> int:
    """Consecutive days (IST), ending today or yesterday, with an interview or practice answer."""
    since = datetime.now(UTC) - timedelta(days=366)
    interview_days = await db.scalars(
        select(InterviewSession.created_at).where(
            InterviewSession.user_id == user_id, InterviewSession.created_at >= since
        )
    )
    practice_days = await db.scalars(
        select(PracticeAttempt.created_at).where(
            PracticeAttempt.user_id == user_id, PracticeAttempt.created_at >= since
        )
    )
    days = {d.astimezone(IST).date() for d in [*interview_days, *practice_days]}
    return count_streak(days, datetime.now(IST).date())


def count_streak(days: set[date], today: date) -> int:
    """Pure helper: a streak still counts if the user hasn't practised yet today."""
    day = today if today in days else today - timedelta(days=1)
    streak = 0
    while day in days:
        streak += 1
        day -= timedelta(days=1)
    return streak


async def usage(db: AsyncSession, days: int) -> dict[str, Any]:
    """Admin view: AI calls, tokens, cost and cache-hit rate per day and per feature."""
    since = datetime.now(UTC) - timedelta(days=days)
    day = func.date_trunc("day", UsageLog.created_at)
    tokens = UsageLog.prompt_tokens + UsageLog.completion_tokens
    hit = func.count().filter(UsageLog.cache_hit)
    per_day = [
        {
            "date": d.date().isoformat(),
            "calls": calls,
            "tokens": int(tok or 0),
            "cost_usd": round(float(cost or 0), 6),
            "cache_hit_rate": round(hits / calls, 3) if calls else 0.0,
        }
        for d, calls, tok, cost, hits in (
            await db.execute(
                select(day, func.count(), func.sum(tokens), func.sum(UsageLog.cost_usd), hit)
                .where(UsageLog.created_at >= since)
                .group_by(day)
                .order_by(day)
            )
        ).all()
    ]
    per_feature = [
        {
            "feature": f,
            "calls": calls,
            "tokens": int(tok or 0),
            "cost_usd": round(float(cost or 0), 6),
            "avg_latency_ms": round(float(lat or 0)),
        }
        for f, calls, tok, cost, lat in (
            await db.execute(
                select(
                    UsageLog.feature,
                    func.count(),
                    func.sum(tokens),
                    func.sum(UsageLog.cost_usd),
                    func.avg(UsageLog.latency_ms),
                )
                .where(UsageLog.created_at >= since)
                .group_by(UsageLog.feature)
                .order_by(func.count().desc())
            )
        ).all()
    ]
    total_calls = sum(d["calls"] for d in per_day)
    users = await db.scalar(select(func.count()).select_from(User))
    return {
        "days": days,
        "total_calls": total_calls,
        "total_tokens": sum(d["tokens"] for d in per_day),
        "total_cost_usd": round(sum(d["cost_usd"] for d in per_day), 6),
        "cache_hit_rate": round(
            sum(d["cache_hit_rate"] * d["calls"] for d in per_day) / total_calls, 3
        )
        if total_calls
        else 0.0,
        "users": int(users or 0),
        "per_day": per_day,
        "per_feature": per_feature,
    }
