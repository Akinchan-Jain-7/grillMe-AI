"""The interviewer agent: a small LangGraph graph whose state lives in the database.

    create:  plan -> prepare_question -> (stop: a question is ready to stream)
    answer:  evaluate -> decide -> prepare_question | finish -> (stop)
    live:    react -> decide -> prepare_question | wrap_up -> (stop); scored in `finish()`

Live (spoken) interviews can't pause for a full evaluation after every answer. `react` is one
quick call that returns a short spoken reaction plus a follow-up if the answer was shallow, and
all answers are scored together when the interview ends.

Each HTTP request runs the graph only until it needs the user again, then the state is saved
to `interview_sessions.state` in the same transaction. A browser refresh or a server restart
simply continues from the saved state (the API keeps no interview state in memory).

Streaming is done outside the graph: `prepare_question` stores the prompt, and the SSE
endpoint streams the model's tokens, then `record_question` saves the turn.
"""

import asyncio
import json
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal, TypedDict
from zoneinfo import ZoneInfo

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import InterviewSession, JobDescription, Match, Question, Resume, TopicMastery, Turn
from app.services import cache, evaluator, llm, practice, reports, retriever
from app.services.retriever import Filters

KNOWLEDGE_DIR = Path(__file__).resolve().parents[2] / "knowledge"
MAX_FOLLOWUPS = 2
SHALLOW_BELOW = 6.0  # overall score under this triggers a follow-up
PLAN_CACHE_SECONDS = 24 * 3600
IST = ZoneInfo("Asia/Kolkata")

LIVE_GREETING = "Hi, thanks for joining me today. Let's get started."
LIVE_SKIPPED = "No problem, let's move on."
LIVE_CLOSING = (
    "That's all my questions. Thank you for your time today. "
    "Give me a moment while I put your report together."
)

SessionType = Literal["technical", "hr", "mixed", "deep_dive"]
Decision = Literal["followup", "next", "finish"]

ANGLES: list[tuple[str, str]] = [
    ("design choice", "Why did you build {name} with {stack}? What alternatives did you consider?"),
    ("trade-off", "What was the biggest trade-off you made in {name}, and what did it cost you?"),
    (
        "scaling",
        "If {name} suddenly had 10x more users, what would break first and how would you fix it?",
    ),
    ("failure", "Tell me about a bug or failure in {name}. How did you find and fix it?"),
    ("what would you change", "If you rebuilt {name} today, what would you do differently?"),
]
ANGLE_KEY_POINTS: dict[str, list[str]] = {
    "design choice": [
        "requirements that drove the choice",
        "alternatives compared",
        "why this option won",
    ],
    "trade-off": ["what was gained", "what was given up", "how the cost was managed"],
    "scaling": [
        "the first bottleneck",
        "how you would measure it",
        "concrete fix such as caching, indexing or horizontal scaling",
    ],
    "failure": ["symptoms", "how you debugged it", "root cause", "fix and prevention"],
    "what would you change": ["honest weakness", "better alternative", "why it is better now"],
}
SKILL_TOPICS: dict[str, str] = {
    "system design": "system-design",
    "kubernetes": "system-design",
    "microservices": "system-design",
    "kafka": "system-design",
    "redis": "system-design",
    "aws": "system-design",
    "sql": "dbms",
    "postgresql": "dbms",
    "mysql": "dbms",
    "mongodb": "dbms",
    "databases": "dbms",
    "python": "python",
    "javascript": "javascript-web",
    "typescript": "javascript-web",
    "react": "javascript-web",
    "node.js": "javascript-web",
    "html": "javascript-web",
    "machine learning": "ml-basics",
    "deep learning": "ml-basics",
    "llm": "ml-basics",
    "rag": "ml-basics",
    "statistics": "ml-basics",
    "pandas": "python",
    "data structures and algorithms": "dsa",
    "oop": "oop",
    "java": "oop",
    "linux": "os",
}
DEFAULT_TOPICS: dict[str, list[str]] = {
    "sde": ["dsa", "dbms", "os", "cn", "oop", "system-design"],
    "service": ["oop", "dbms", "os", "cn", "python", "javascript-web"],
    "ai-ml": ["ml-basics", "python", "dsa", "system-design"],
    "data": ["dbms", "ml-basics", "python"],
    "hr": ["hr-behavioural"],
}


def _require[T](value: T | None) -> T:
    """Rows the saved state points at must exist; if not, the state is corrupt."""
    if value is None:
        raise InterviewError("Interview data is inconsistent, please start a new one", 500)
    return value


class InterviewError(Exception):
    """A request that conflicts with the interview's current state (HTTP 409/422)."""

    def __init__(self, message: str, status: int = 409) -> None:
        super().__init__(message)
        self.status = status


class InterviewState(TypedDict, total=False):
    entry: Literal["plan", "answer", "live_answer"]
    phase: Literal["ask_ready", "await_answer", "wrap_up", "finished"]
    config: dict[str, Any]
    items: list[dict[str, Any]]
    item_index: int
    followups: int
    turn_index: int
    pending: dict[str, Any] | None  # prompt (or, live, the ready text) + metadata
    current: dict[str, Any] | None  # metadata of the question waiting for an answer
    current_turn_id: str | None
    turn_topics: dict[str, str]
    turn_meta: dict[str, dict[str, Any]]  # live only: what `finish()` needs to score each turn
    asked_question_ids: list[str]
    answer: dict[str, Any]  # input to `evaluate`: text, mode, skipped
    last_eval: dict[str, Any]
    decision: str


@dataclass
class Context:
    db: AsyncSession
    user_id: uuid.UUID
    session_id: uuid.UUID


# --- presets and planning (pure functions) -----------------------------------------------


def load_presets() -> dict[str, dict[str, Any]]:
    presets = json.loads((KNOWLEDGE_DIR / "presets.json").read_text(encoding="utf-8"))
    return {p["key"]: p for p in presets}


def role_tag_for(role: str) -> str:
    r = role.lower()
    if any(w in r for w in ("ml", "machine learning", "ai ", "ai/", "data scientist")):
        return "ai-ml"
    if "data" in r or "analyst" in r:
        return "data"
    if "associate" in r or "service" in r:
        return "service"
    return "sde"


def default_mix(session_type: str, n: int) -> dict[str, int]:
    if session_type == "technical":
        return {"technical": n, "project": 0, "hr": 0}
    if session_type == "hr":
        return {"technical": 0, "project": 0, "hr": n}
    if session_type == "deep_dive":
        return {"technical": 0, "project": n, "hr": 0}
    hr = max(1, n // 5) if n >= 3 else 0
    project = max(1, n // 4) if n >= 3 else 0
    return {"technical": n - hr - project, "project": project, "hr": hr}


def gap_topics(missing_skills: list[str]) -> list[str]:
    return list(dict.fromkeys(SKILL_TOPICS[s] for s in missing_skills if s in SKILL_TOPICS))


def make_plan(
    config: dict[str, Any],
    projects: list[dict[str, Any]],
    gaps: list[str],
    weak: list[str],
) -> list[dict[str, Any]]:
    """Ordered plan items. Technical topics are visited JD gaps first, then the user's weak
    topics, then the preset's topics. Project items cycle through 1-2 resume projects and
    the deep-dive angles. HR questions come last, like a real loop."""
    n = int(config["num_questions"])
    mix = dict(config.get("mix") or default_mix(config["type"], n))
    if not projects:  # nothing to deep-dive into: ask technical questions instead
        mix["technical"] = mix.get("technical", 0) + mix.get("project", 0)
        mix["project"] = 0
    base_topics = [t for t in config["topics"] if t != "hr-behavioural"] or DEFAULT_TOPICS["sde"]
    tech_topics = list(dict.fromkeys([*gaps, *[w for w in weak if w in base_topics], *base_topics]))
    tech_topics = [t for t in tech_topics if t != "hr-behavioural"]

    items: list[dict[str, Any]] = []
    for i in range(mix.get("technical", 0)):
        items.append({"kind": "technical", "topic": tech_topics[i % len(tech_topics)]})
    chosen = projects[:2]
    for i in range(mix.get("project", 0)):
        project = chosen[i % len(chosen)]
        angle, template = ANGLES[(i // len(chosen)) % len(ANGLES)]
        items.append({
            "kind": "project",
            "topic": "projects",
            "project": {k: project.get(k) for k in ("name", "stack", "summary")},
            "angle": angle,
            "draft": template.format(
                name=project.get("name") or "your project",
                stack=", ".join(project.get("stack") or []) or "that stack",
            ),
        })  # fmt: skip
    for _ in range(mix.get("hr", 0)):
        items.append({"kind": "hr", "topic": "hr-behavioural"})

    curve = config.get("difficulty_curve") or []
    for i, item in enumerate(items):
        item["difficulty"] = curve[i] if i < len(curve) else config["difficulty"]
    return items


def decide(overall: float, skipped: bool, followups: int, is_last_item: bool) -> Decision:
    """After an answer: probe a shallow answer (at most twice per item), else move on."""
    if not skipped and overall < SHALLOW_BELOW and followups < MAX_FOLLOWUPS:
        return "followup"
    return "finish" if is_last_item else "next"


# --- graph nodes -------------------------------------------------------------------------


async def plan_node(state: InterviewState, runtime: Runtime[Context]) -> dict[str, Any]:
    ctx = runtime.context
    session = _require(await ctx.db.get(InterviewSession, ctx.session_id))
    config = state["config"]
    key = cache.make_key(
        "plan", str(session.resume_id), str(session.jd_id), config["type"], config["role"],
        config["difficulty"], config["num_questions"], config.get("preset"),
    )  # fmt: skip
    items = await cache.get(key)
    if items is None:
        projects: list[dict[str, Any]] = []
        if session.resume_id:
            resume = await ctx.db.get(Resume, session.resume_id)
            projects = list(resume.parsed.get("projects", [])) if resume else []
        missing: list[str] = []
        if session.resume_id and session.jd_id:
            match = await ctx.db.scalar(
                select(Match).where(
                    Match.resume_id == session.resume_id, Match.jd_id == session.jd_id
                )
            )
            missing = list(match.missing_skills) if match else []
        if not missing and session.jd_id:
            jd = await ctx.db.get(JobDescription, session.jd_id)
            missing = list(jd.parsed.get("required_skills", [])) if jd else []
        weak = list(
            await ctx.db.scalars(
                select(TopicMastery.topic)
                .where(TopicMastery.user_id == ctx.user_id, TopicMastery.score < 6)
                .order_by(TopicMastery.score)
                .limit(3)
            )
        )
        items = make_plan(config, projects, gap_topics(missing), weak)
        await cache.set(key, items, ttl_seconds=PLAN_CACHE_SECONDS)
    return {"items": items, "item_index": 0, "followups": 0, "turn_index": 0}


_ASK_SYSTEM = (
    "You are GrillMe, a friendly but demanding interviewer. Ask exactly ONE interview "
    "question, in one or two sentences, adapted to the candidate's target role and level. "
    "Do not answer it, do not add preamble, output only the question. " + llm.SAFETY_RULES
)


async def _find_seed(
    db: AsyncSession, topic: str, difficulty: str, role_tag: str, exclude: set[str], query: str
) -> retriever.Hit | None:
    """Best unseen bank question, relaxing filters if the strict ones find nothing."""
    for filters in (
        Filters(topics=(topic,), difficulty=difficulty, role=role_tag),
        Filters(topics=(topic,), difficulty=difficulty),
        Filters(topics=(topic,)),
    ):
        hits = await retriever.search(
            db,
            query,
            kind="question",
            filters=filters,
            k=1,
            exclude_ids=exclude,
            mode=retriever.QUESTION_MODE,
        )
        if hits:
            return hits[0]
    return None


async def prepare_question_node(state: InterviewState, runtime: Runtime[Context]) -> dict[str, Any]:
    ctx = runtime.context
    db = ctx.db
    config = state["config"]
    live = bool(config.get("live"))
    reaction = state.get("last_eval", {}).get("reaction", LIVE_GREETING) if live else ""
    if state.get("decision") == "followup" and state.get("current"):
        if live:
            follow_meta = {
                **(state["current"] or {}),
                "is_followup": True,
                "source_ids": [],
                "reaction": reaction,
            }
            text = state["last_eval"]["follow_up"]
            return {"pending": {"text": text, "meta": follow_meta}, "phase": "ask_ready"}
        return {"pending": await _followup_prompt(db, state), "phase": "ask_ready"}

    item = state["items"][state["item_index"]]
    role = config["role"]
    meta: dict[str, Any] = {
        "kind": item["kind"],
        "topic": item["topic"],
        "difficulty": item["difficulty"],
        "is_followup": False,
        "item_index": state["item_index"],
        "source_ids": [],
        "key_points": [],
        "sources": [],
    }
    if item["kind"] == "project":
        project = item["project"]
        draft = item["draft"]
        meta["key_points"] = ANGLE_KEY_POINTS[item["angle"]]
        notes = await retriever.search(
            db, " ".join([*(project.get("stack") or []), item["angle"]]), kind="chunk", k=2
        )
        context = llm.wrap_data("candidate_project", json.dumps(project))
        instruction = f"Deep-dive angle: {item['angle']}. Ask about this specific project."
    else:
        exclude = await retriever.recently_asked_question_ids(db, ctx.user_id)
        exclude |= set(state.get("asked_question_ids", []))
        query = (
            f"{reports.TOPIC_NAMES.get(item['topic'], item['topic'])} interview question for {role}"
        )
        seed = await _find_seed(
            db, item["topic"], item["difficulty"], config["role_tag"], exclude, query
        )
        if seed is None:
            draft = (
                f"Walk me through a {item['topic']} concept you used recently, and why it mattered."
            )
        else:
            draft = seed.text
            meta["source_ids"] = [seed.id]
            question = await db.get(Question, uuid.UUID(seed.id))
            meta["key_points"] = list(question.key_points) if question else []
        notes = await retriever.search(
            db, draft, kind="chunk", filters=Filters(topics=(item["topic"],)), k=2
        )
        context = ""
        instruction = "Keep the question's intent; you may adapt its wording to the role."
    meta["sources"] = [{"ref": h.ref, "text": h.text} for h in notes]
    if live:  # ask the planned question as written: no model call, so no silence
        meta["reaction"] = reaction
        return {"pending": {"text": draft, "meta": meta}, "phase": "ask_ready"}
    messages: list[llm.Message] = [
        {"role": "system", "content": _ASK_SYSTEM},
        {
            "role": "user",
            "content": (
                f"Target role: {role}. Difficulty: {item['difficulty']}.\n{instruction}\n"
                f"{context}\nDraft question: {draft}"
            ),
        },
    ]
    return {"pending": {"messages": messages, "meta": meta}, "phase": "ask_ready"}


async def _followup_prompt(db: AsyncSession, state: InterviewState) -> dict[str, Any]:
    current = dict(state["current"] or {})
    turn = _require(await db.get(Turn, uuid.UUID(str(state["current_turn_id"]))))
    last = state.get("last_eval", {})
    gaps = [
        p
        for p in current.get("key_points", [])
        if p.lower() not in (turn.answer_text or "").lower()
    ]
    probe = gaps[0] if gaps else "a concrete example from your own work"
    draft = f"Let's dig deeper. Can you explain {probe}?"
    messages: list[llm.Message] = [
        {"role": "system", "content": _ASK_SYSTEM + " This is a follow-up to a shallow answer."},
        {
            "role": "user",
            "content": (
                f"{llm.wrap_data('previous_question', turn.question)}\n"
                f"{llm.wrap_data('candidate_answer', (turn.answer_text or '')[:3000])}\n"
                f"Interviewer notes: {' '.join(last.get('feedback', []))}\n"
                "Ask one probing follow-up about the weakest part of the answer.\n"
                f"Draft question: {draft}"
            ),
        },
    ]
    meta = {**current, "is_followup": True, "source_ids": []}
    return {"messages": messages, "meta": meta}


async def evaluate_node(state: InterviewState, runtime: Runtime[Context]) -> dict[str, Any]:
    ctx = runtime.context
    current = state["current"] or {}
    turn = _require(await ctx.db.get(Turn, uuid.UUID(str(state["current_turn_id"]))))
    answer = state["answer"]
    if answer.get("skipped"):
        result = evaluator.skipped_evaluation(current["topic"], current.get("key_points", []))
        turn.skipped = True
    else:
        result = await evaluator.evaluate(
            question=turn.question,
            answer=answer["text"],
            kind=current["kind"],
            topic=current["topic"],
            key_points=current.get("key_points", []),
            sources=[evaluator.Source(**s) for s in current.get("sources", [])],
            used_hint=turn.used_hint,
            user_id=ctx.user_id,
        )
        turn.answer_text = answer["text"]
        turn.answer_mode = answer.get("mode", "text")
        await practice.update_mastery(ctx.db, ctx.user_id, current["topic"], result.overall)
    _save_evaluation(turn, result)
    return {"last_eval": result.model_dump(), "phase": "await_answer"}


def _save_evaluation(turn: Turn, result: evaluator.Evaluation) -> None:
    turn.scores = {**result.scores, "overall": result.overall, "citations": result.citations}
    turn.feedback = "\n".join(result.feedback)
    turn.ideal_answer = result.ideal_answer
    turn.latency_ms = result.latency_ms


class LiveReaction(BaseModel):
    shallow: bool
    reaction: str
    follow_up: str


_REACT_SYSTEM = (
    "You are GrillMe, a friendly but demanding interviewer in a live spoken interview. You just "
    "heard the candidate's answer (a speech transcript, so ignore small transcription errors). "
    "Return: `shallow`, true if the answer is vague, wrong or misses the main points; "
    "`reaction`, one short natural spoken sentence (at most 15 words) that acknowledges what "
    "they said without giving a score, the right answer, or a question; `follow_up`, one short "
    "spoken question that probes the weakest part of their answer. Plain speech only, no "
    "markdown. " + llm.SAFETY_RULES
)


async def react_node(state: InterviewState, runtime: Runtime[Context]) -> dict[str, Any]:
    """Live mode: save the answer and react to it out loud. Scoring waits for `finish()`."""
    ctx = runtime.context
    current = state["current"] or {}
    turn = _require(await ctx.db.get(Turn, uuid.UUID(str(state["current_turn_id"]))))
    answer = state["answer"]
    points = current.get("key_points", [])
    if answer.get("skipped"):
        turn.skipped = True
        _save_evaluation(turn, evaluator.skipped_evaluation(current["topic"], points))
        result = LiveReaction(shallow=False, reaction=LIVE_SKIPPED, follow_up="")
    else:
        turn.answer_text = answer["text"]
        turn.answer_mode = answer.get("mode", "text")
        messages: list[llm.Message] = [
            {"role": "system", "content": _REACT_SYSTEM},
            {
                "role": "user",
                "content": (
                    f"A strong answer covers: {'; '.join(points) or '(none provided)'}\n"
                    f"{llm.wrap_data('question', turn.question)}\n"
                    f"{llm.wrap_data('answer', answer['text'][:3000])}"
                ),
            },
        ]
        result = await llm.chat_structured(
            LiveReaction,
            messages,
            feature="react",
            user_id=ctx.user_id,
            effort=get_settings().openai_live_reasoning_effort,
        )
    # decide() works on scores, so map the yes/no judgement to the ends of the scale
    shallow = result.shallow and bool(result.follow_up.strip())
    return {"last_eval": {**result.model_dump(), "overall": 0.0 if shallow else 10.0}}


async def wrap_up_node(state: InterviewState) -> dict[str, Any]:
    """Live mode: nothing left to ask. The client says goodbye, then calls /finish to score."""
    return {"phase": "wrap_up", "pending": None, "current_turn_id": None}


async def decide_node(state: InterviewState) -> dict[str, Any]:
    current = state["current"] or {}
    is_last = state["item_index"] >= len(state["items"]) - 1
    decision = decide(
        overall=float(state["last_eval"]["overall"]),
        skipped=bool(state["answer"].get("skipped")),
        followups=state["followups"],
        is_last_item=is_last,
    )
    update: dict[str, Any] = {"decision": decision}
    if decision == "followup":
        update["followups"] = state["followups"] + 1
    elif decision == "next":
        update["item_index"] = int(current.get("item_index", state["item_index"])) + 1
        update["followups"] = 0
    return update


async def finish_node(state: InterviewState, runtime: Runtime[Context]) -> dict[str, Any]:
    ctx = runtime.context
    session = _require(await ctx.db.get(InterviewSession, ctx.session_id))
    session.state = {**session.state, **state}  # report reads turn topics from the state
    await _close(ctx.db, session)
    return {"phase": "finished", "pending": None, "current": None, "current_turn_id": None}


def _after_decide(state: InterviewState) -> str:
    if state["decision"] != "finish":
        return "prepare_question"
    return "wrap_up" if state["config"].get("live") else "finish"


def _build_graph() -> Any:
    graph = StateGraph(InterviewState, context_schema=Context)
    graph.add_node("plan", plan_node)
    graph.add_node("prepare_question", prepare_question_node)
    graph.add_node("evaluate", evaluate_node)
    graph.add_node("decide", decide_node)
    graph.add_node("finish", finish_node)
    graph.add_node("react", react_node)
    graph.add_node("wrap_up", wrap_up_node)
    graph.add_conditional_edges(
        START,
        lambda s: s["entry"],
        {"plan": "plan", "answer": "evaluate", "live_answer": "react"},
    )
    graph.add_edge("plan", "prepare_question")
    graph.add_edge("evaluate", "decide")
    graph.add_edge("react", "decide")
    graph.add_conditional_edges("decide", _after_decide, ["finish", "wrap_up", "prepare_question"])
    graph.add_edge("prepare_question", END)
    graph.add_edge("finish", END)
    graph.add_edge("wrap_up", END)
    return graph.compile()


GRAPH = _build_graph()


async def _run(db: AsyncSession, session: InterviewSession, state: InterviewState) -> None:
    ctx = Context(db=db, user_id=session.user_id, session_id=session.id)
    result = await GRAPH.ainvoke(state, context=ctx)
    result.pop("entry", None)
    result.pop("answer", None)
    session.state = {**session.state, **dict(result)}  # new dict so SQLAlchemy sees the change


# --- public service functions (called by routes/interviews.py) -----------------------------


def start_of_today_ist() -> datetime:
    now = datetime.now(IST)
    return now.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(UTC)


async def check_daily_limit(db: AsyncSession, user_id: uuid.UUID, is_demo: bool) -> int | None:
    """Seconds until midnight IST if today's limit is reached, else None."""
    settings = get_settings()
    limit = settings.demo_max_sessions_per_day if is_demo else settings.max_sessions_per_day
    since = start_of_today_ist()
    count = await db.scalar(
        select(func.count())
        .select_from(InterviewSession)
        .where(InterviewSession.user_id == user_id, InterviewSession.created_at >= since)
    )
    if (count or 0) < limit:
        return None
    return int((since + timedelta(days=1) - datetime.now(UTC)).total_seconds()) + 1


def resolve_config(
    preset: str | None,
    session_type: str | None,
    role: str | None,
    difficulty: str | None,
    num_questions: int | None,
) -> dict[str, Any]:
    if preset:
        presets = load_presets()
        if preset not in presets:
            raise InterviewError(f"Unknown preset '{preset}'", status=422)
        p = presets[preset]
        return {
            "preset": preset,
            "type": p["type"],
            "role": role or p["role"],
            "role_tag": p["role_tag"],
            "difficulty": difficulty or "medium",
            "num_questions": p["num_questions"],
            "mix": p["mix"],
            "topics": p["topics"],
            "difficulty_curve": p["difficulty_curve"],
        }
    session_type = session_type or "technical"
    role = role or "Software Engineer"
    tag = "hr" if session_type == "hr" else role_tag_for(role)
    return {
        "preset": None,
        "type": session_type,
        "role": role,
        "role_tag": tag,
        "difficulty": difficulty or "medium",
        "num_questions": num_questions or 5,
        "mix": None,
        "topics": DEFAULT_TOPICS[tag],
        "difficulty_curve": None,
    }


async def create_session(
    db: AsyncSession,
    user_id: uuid.UUID,
    config: dict[str, Any],
    resume: Resume | None,
    jd: JobDescription | None,
) -> InterviewSession:
    if config["type"] == "deep_dive" and not (resume and resume.parsed.get("projects")):
        raise InterviewError(
            "Project deep-dive needs a resume with at least one project.", status=422
        )
    session = InterviewSession(
        user_id=user_id,
        resume_id=resume.id if resume else None,
        jd_id=jd.id if jd else None,
        type=config["type"],
        role=config["role"],
        difficulty=config["difficulty"],
        num_questions=config["num_questions"],
        state={},
    )
    db.add(session)
    await db.flush()
    initial: InterviewState = {
        "entry": "plan",
        "config": config,
        "turn_topics": {},
        "asked_question_ids": [],
        "current": None,
        "current_turn_id": None,
    }
    await _run(db, session, initial)
    await db.commit()
    return session


async def lock_session(
    db: AsyncSession, session_id: uuid.UUID, user_id: uuid.UUID
) -> InterviewSession:
    """Load and row-lock the user's session (SELECT ... FOR UPDATE), or raise 404.
    Concurrent requests on the same interview wait here, so they can't both act."""
    session = await db.scalar(
        select(InterviewSession)
        .where(InterviewSession.id == session_id, InterviewSession.user_id == user_id)
        .with_for_update()
    )
    if session is None:
        raise InterviewError("Not found", status=404)
    return session


def is_live(session: InterviewSession) -> bool:
    return bool(session.state.get("config", {}).get("live"))


def progress(session: InterviewSession) -> dict[str, Any]:
    state = session.state
    items = state.get("items", [])
    pending_meta = (state.get("pending") or {}).get("meta")
    if state.get("phase") == "ask_ready" and pending_meta:
        current = pending_meta
    else:
        current = state.get("current") or {}
    position = int(current.get("item_index", state.get("item_index", 0)))
    return {
        "phase": state.get("phase", "finished"),
        "question_number": min(position + 1, len(items)),
        "total_questions": len(items),
        "is_followup": bool(current.get("is_followup", False)),
        "live": is_live(session),
    }


async def record_question(
    db: AsyncSession, session_id: uuid.UUID, user_id: uuid.UUID, text: str
) -> Turn:
    """Save the streamed question as a new turn and wait for the answer."""
    session = await lock_session(db, session_id, user_id)
    state = dict(session.state)
    if state.get("phase") == "await_answer" and state.get("current_turn_id"):
        existing = _require(await db.get(Turn, uuid.UUID(state["current_turn_id"])))
        return existing  # another request recorded it first
    if state.get("phase") != "ask_ready":
        raise InterviewError("No question is waiting to be asked")
    meta = state["pending"]["meta"]
    turn = Turn(
        session_id=session.id,
        index=state["turn_index"],
        question=text.strip() or "Tell me more about that.",
        is_followup=meta["is_followup"],
        source_ids=meta["source_ids"],
    )
    db.add(turn)
    await db.flush()
    state.update(
        phase="await_answer",
        current=meta,
        current_turn_id=str(turn.id),
        pending=None,
        turn_index=state["turn_index"] + 1,
        turn_topics={**state.get("turn_topics", {}), str(turn.index): meta["topic"]},
        asked_question_ids=[*state.get("asked_question_ids", []), *meta["source_ids"]],
    )
    if is_live(session):
        state["turn_meta"] = {**state.get("turn_meta", {}), str(turn.index): meta}
    session.state = state
    await db.commit()
    return turn


async def stream_question(
    db: AsyncSession, session_id: uuid.UUID, user_id: uuid.UUID
) -> AsyncIterator[tuple[str, dict[str, Any]]]:
    """Yield (event, data) pairs: `token` chunks, then the final `question`, then `done`.
    Live interviews send `closing` instead of a question when there is nothing left to ask."""
    session = await db.scalar(
        select(InterviewSession).where(
            InterviewSession.id == session_id, InterviewSession.user_id == user_id
        )
    )
    if session is None:
        raise InterviewError("Not found", status=404)
    state = session.state
    await db.commit()  # don't hold a transaction open while the model streams

    if session.status != "active" or state.get("phase") == "finished":
        yield "done", {"status": session.status}
        return
    if state.get("phase") == "wrap_up":
        yield "closing", {"text": LIVE_CLOSING}
        yield "done", {"status": session.status}
        return
    if state.get("phase") == "await_answer":  # e.g. after a page refresh: resend it
        turn = _require(await db.get(Turn, uuid.UUID(state["current_turn_id"])))
        yield "question", _question_event(turn, session)
        yield "done", {"status": session.status}
        return

    chunks: list[str] = []
    if "text" in state["pending"]:  # live mode: the question is already written
        chunks.append(state["pending"]["text"])
    else:
        async for token in llm.chat_stream(
            state["pending"]["messages"], feature="ask", user_id=user_id
        ):
            chunks.append(token)
            yield "token", {"text": token}
    turn = await record_question(db, session_id, user_id, "".join(chunks))
    session = _require(await db.get(InterviewSession, session_id))
    yield "question", _question_event(turn, session)
    yield "done", {"status": session.status}


def _question_event(turn: Turn, session: InterviewSession) -> dict[str, Any]:
    return {
        "turn_id": str(turn.id),
        "index": turn.index,
        "question": turn.question,
        "is_followup": turn.is_followup,
        "progress": progress(session),
        "reaction": (session.state.get("current") or {}).get("reaction", ""),
    }


def current_speech(session: InterviewSession, question: str | None) -> str:
    """What the interviewer should say right now. The text always comes from our own state,
    never from the request, so the paid voice can't be used to read arbitrary text."""
    if session.status == "active" and session.state.get("phase") == "wrap_up":
        return LIVE_CLOSING
    if session.status != "active" or question is None:
        raise InterviewError("The interviewer has nothing to say right now")
    reaction = (session.state.get("current") or {}).get("reaction", "")
    return f"{reaction} {question}".strip()


async def submit_answer(
    db: AsyncSession,
    session_id: uuid.UUID,
    user_id: uuid.UUID,
    *,
    text: str = "",
    mode: str = "text",
    skipped: bool = False,
) -> tuple[Turn, InterviewSession]:
    session = await lock_session(db, session_id, user_id)
    if session.status != "active":
        raise InterviewError("This interview is already finished")
    if session.state.get("phase") != "await_answer":
        raise InterviewError("This question was already answered")
    turn_id = uuid.UUID(session.state["current_turn_id"])
    state: InterviewState = {
        **session.state,  # type: ignore[typeddict-item]
        "entry": "live_answer" if is_live(session) else "answer",
        "answer": {"text": text, "mode": mode, "skipped": skipped},
    }
    await _run(db, session, state)
    await db.commit()
    turn = _require(await db.get(Turn, turn_id))
    return turn, session


async def use_hint(db: AsyncSession, session_id: uuid.UUID, user_id: uuid.UUID) -> str:
    session = await lock_session(db, session_id, user_id)
    if session.status != "active" or session.state.get("phase") != "await_answer":
        raise InterviewError("There is no open question to give a hint for")
    turn = _require(await db.get(Turn, uuid.UUID(session.state["current_turn_id"])))
    if turn.used_hint:
        raise InterviewError("You already used the hint for this question")
    turn.used_hint = True
    await db.commit()
    points = (session.state.get("current") or {}).get("key_points") or []
    if points:
        return f"Think about: {points[0]}. (Using a hint costs 1 point.)"
    return "Structure it: what it is, how it works, a trade-off, and an example."


async def _close(db: AsyncSession, session: InterviewSession) -> None:
    turns = list(await db.scalars(select(Turn).where(Turn.session_id == session.id)))
    report = reports.build_report(session, turns)
    session.report = report
    session.overall_score = report["overall_score"]
    session.status = "finished"
    session.finished_at = datetime.now(UTC)
    session.state = {**session.state, "phase": "finished", "pending": None}


async def _score_live_answers(db: AsyncSession, session: InterviewSession) -> None:
    """Score every answer that has no score yet, all at once (about one answer's wait, not N).
    If some fail, the ones that worked are saved and a retry only scores the rest."""
    turns = await db.scalars(
        select(Turn)
        .where(Turn.session_id == session.id, Turn.answer_text.is_not(None))
        .order_by(Turn.index)
    )
    todo = [t for t in turns if t.scores is None]
    metas = [session.state["turn_meta"][str(t.index)] for t in todo]
    results = await asyncio.gather(
        *(
            evaluator.evaluate(
                question=turn.question,
                answer=turn.answer_text or "",
                kind=meta["kind"],
                topic=meta["topic"],
                key_points=meta["key_points"],
                sources=[evaluator.Source(**s) for s in meta["sources"]],
                used_hint=turn.used_hint,
                user_id=session.user_id,
            )
            for turn, meta in zip(todo, metas, strict=True)
        ),
        return_exceptions=True,
    )
    failure: BaseException | None = None
    for turn, result in zip(todo, results, strict=True):
        if isinstance(result, BaseException):
            failure = result
            continue
        _save_evaluation(turn, result)
        await practice.update_mastery(db, session.user_id, result.topic, result.overall)
    if failure is not None:
        await db.commit()
        raise failure


async def finish(db: AsyncSession, session_id: uuid.UUID, user_id: uuid.UUID) -> InterviewSession:
    """Idempotent: finishing a finished interview just returns it."""
    session = await lock_session(db, session_id, user_id)
    if session.status == "active":
        if is_live(session):
            await _score_live_answers(db, session)
        await _close(db, session)
    await db.commit()
    return session


# --- deterministic fake question writer (LLM_PROVIDER=fake) --------------------------------


def _fake_question(messages: list[llm.Message]) -> str:
    content = messages[-1]["content"]
    return content.rsplit("Draft question: ", 1)[-1].strip()


def _fake_reaction(messages: list[llm.Message]) -> dict[str, object]:
    """Very short answers get a follow-up, everything else moves on."""
    answer = messages[-1]["content"].split('<data name="answer">', 1)[-1].split("</data>")[0]
    shallow = len(answer.split()) < 8
    return {
        "shallow": shallow,
        "reaction": "Okay, let me dig into that." if shallow else "Thanks, that makes sense.",
        "follow_up": "Can you give me a concrete example from your own work?",
    }


llm.fake_responders["ask"] = _fake_question
llm.fake_responders["react"] = _fake_reaction
