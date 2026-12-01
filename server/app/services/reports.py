"""End-of-interview report (Phase 6 adds dashboard aggregates here too)."""

from collections import defaultdict
from typing import Any

from app.models import InterviewSession, Turn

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
                "is_followup": t.is_followup,
                "topic": topic,
                "answer": t.answer_text,
                "skipped": t.skipped,
                "used_hint": t.used_hint,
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
