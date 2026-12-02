"""GrillMe AI evaluation: the source of every number in the README (brief §12).

Run from `server/` with the stack's database up and the knowledge base ingested (PowerShell):

    uv run python ../eval/run_eval.py --sections retrieval,repeat,caching,performance
    uv run python ../eval/run_eval.py --sections scoring      # needs your labels

Sections:
- retrieval:   Recall@5 and MRR on eval/retrieval_set.json for vector / fts / hybrid / hybrid_mmr
- repeat:      how often a user sees a bank question again across 5 simulated sessions,
               with and without the "asked in the last 7 days" filter
- scoring:     evaluator vs your human scores (eval/answers_labeled.json): Spearman, MAE, and the
               standard deviation over 3 runs per answer (consistency)
- performance: avg / p95 latency of question generation and answer evaluation, tokens and cost
               per full interview (from usage_logs)
- caching:     the same interview script cold vs warm: embedding calls saved, cache hit rate,
               average latency change

With LLM_PROVIDER=fake everything runs for free, but the numbers only test the plumbing: results
are written under eval/results/fake/ and must never be quoted. Real numbers need
LLM_PROVIDER=openai (results in eval/results/).
"""

import argparse
import asyncio
import json
import math
import statistics
import sys
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))

from sqlalchemy import delete, func, select  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.db import get_sessionmaker  # noqa: E402
from app.models import Question, UsageLog, User  # noqa: E402
from app.security import hash_password  # noqa: E402
from app.services import cache, evaluator, interviewer, retriever  # noqa: E402

EVAL_DIR = ROOT / "eval"
EVAL_EMAIL = "eval-runner@grillme-ai.dev"
MODES: list[retriever.Mode] = ["vector", "fts", "hybrid", "hybrid_mmr"]


# --- small, explainable metric helpers ----------------------------------------------------


def recall_at_k(ranked: list[str], relevant: set[str], k: int = 5) -> float:
    return len(set(ranked[:k]) & relevant) / len(relevant) if relevant else 0.0


def reciprocal_rank(ranked: list[str], relevant: set[str]) -> float:
    for i, ref in enumerate(ranked, start=1):
        if ref in relevant:
            return 1.0 / i
    return 0.0


def ranks(values: list[float]) -> list[float]:
    """Average ranks (1-based), ties share the mean rank: the basis of Spearman."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    result = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for k in range(i, j + 1):
            result[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return result


def spearman(a: list[float], b: list[float]) -> float:
    """Pearson correlation of the ranks."""
    ra, rb = ranks(a), ranks(b)
    ma, mb = statistics.fmean(ra), statistics.fmean(rb)
    cov = sum((x - ma) * (y - mb) for x, y in zip(ra, rb, strict=True))
    var = math.sqrt(sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb))
    return cov / var if var else 0.0


def p95(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, math.ceil(0.95 * len(ordered)) - 1)]


@dataclass
class Report:
    provider: str
    started: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    sections: dict[str, Any] = field(default_factory=dict)


# --- sections ---------------------------------------------------------------------------


async def eval_retrieval(db: AsyncSession) -> dict[str, Any]:
    data = json.loads((EVAL_DIR / "retrieval_set.json").read_text(encoding="utf-8"))
    out: dict[str, Any] = {"queries": len(data["queries"])}
    for kind, key in (("chunk", "chunks"), ("question", "questions")):
        per_mode = {}
        for mode in MODES:
            recalls, rrs = [], []
            for item in data["queries"]:
                relevant = set(item[key])
                if not relevant:
                    continue
                hits = await retriever.search(db, item["query"], kind=kind, k=20, mode=mode)  # type: ignore[arg-type]
                ranked = [h.ref for h in hits]
                recalls.append(recall_at_k(ranked, relevant))
                rrs.append(reciprocal_rank(ranked, relevant))
            per_mode[mode] = {
                "recall_at_5": round(statistics.fmean(recalls), 3),
                "mrr": round(statistics.fmean(rrs), 3),
            }
        out[key] = per_mode
    return out


async def eval_repeat_rate(db: AsyncSession, user: User) -> dict[str, Any]:
    """5 simulated technical sessions of 5 questions over the SDE topics."""
    topics = interviewer.DEFAULT_TOPICS["sde"]
    result = {}
    for label, use_filter in (("without_filter", False), ("with_filter", True)):
        seen: list[str] = []
        for session in range(5):
            for i in range(5):
                topic = topics[(session * 5 + i) % len(topics)]
                exclude = set(seen) if use_filter else set()
                hits = await retriever.search(
                    db,
                    f"{topic} interview question",
                    kind="question",
                    filters=retriever.Filters(topics=(topic,)),
                    k=1,
                    exclude_ids=exclude,
                )
                if hits:
                    seen.append(hits[0].id)
        repeats = len(seen) - len(set(seen))
        result[label] = {"questions": len(seen), "repeats": repeats,
                         "repeat_rate": round(repeats / len(seen), 3) if seen else 0.0}  # fmt: skip
    return result


async def eval_scoring(db: AsyncSession, user: User) -> dict[str, Any]:
    data = json.loads((EVAL_DIR / "answers_labeled.json").read_text(encoding="utf-8"))
    items = [a for a in data["answers"] if a.get("human_overall") is not None]
    if len(items) < 10:
        return {"skipped": f"only {len(items)} labelled answers; label at least 10 (30 planned)"}
    humans, models, spreads = [], [], []
    for item in items:
        question = await db.scalar(select(Question).where(Question.ref == item["question_ref"]))
        if question is None:
            continue
        notes = await retriever.search(
            db, question.text, kind="chunk",
            filters=retriever.Filters(topics=(question.topic,)), k=2,
        )  # fmt: skip
        runs = []
        for _ in range(3):
            result = await evaluator.evaluate(
                question=question.text,
                answer=item["answer"],
                kind="hr" if question.topic == "hr-behavioural" else "technical",
                topic=question.topic,
                key_points=list(question.key_points),
                sources=[evaluator.Source(ref=h.ref, text=h.text) for h in notes],
                used_hint=False,
                user_id=user.id,
            )
            runs.append(result.overall)
        humans.append(float(item["human_overall"]))
        models.append(statistics.fmean(runs))
        spreads.append(statistics.pstdev(runs))
    return {
        "answers": len(humans),
        "spearman": round(spearman(humans, models), 3),
        "mae": round(statistics.fmean(abs(h - m) for h, m in zip(humans, models, strict=True)), 2),
        "mean_std_dev_3_runs": round(statistics.fmean(spreads), 2),
    }


SCRIPT_ANSWERS = [
    "It is a way to organise data so lookups are fast; for example a hash table gives O(1) "
    "average lookups, with collisions handled by chaining, at the cost of extra memory.",
    "I would start with requirements, then pick the simplest design, measure, and only then "
    "optimise the bottleneck, for example by adding an index or a cache.",
]


async def run_interview(db: AsyncSession, user: User) -> dict[str, list[float]]:
    """One technical interview of 4 questions driven through the real service functions."""
    config = interviewer.resolve_config(None, "technical", "Software Engineer", "medium", 4)
    session = await interviewer.create_session(db, user.id, config, None, None)
    ask_ms, eval_ms = [], []
    for i in range(12):
        start = time.perf_counter()
        async for _event, _data in interviewer.stream_question(db, session.id, user.id):
            pass
        ask_ms.append((time.perf_counter() - start) * 1000)
        start = time.perf_counter()
        _, session = await interviewer.submit_answer(
            db, session.id, user.id, text=SCRIPT_ANSWERS[i % len(SCRIPT_ANSWERS)]
        )
        eval_ms.append((time.perf_counter() - start) * 1000)
        if session.status == "finished":
            break
    return {"ask_ms": ask_ms, "eval_ms": eval_ms}


async def usage_since(db: AsyncSession, since: datetime, user_id: uuid.UUID) -> dict[str, Any]:
    row = (
        await db.execute(
            select(
                func.count(),
                func.coalesce(func.sum(UsageLog.prompt_tokens + UsageLog.completion_tokens), 0),
                func.coalesce(func.sum(UsageLog.cost_usd), 0.0),
                func.count().filter(UsageLog.feature.in_(["embed", "retrieve", "match"]) & ~UsageLog.cache_hit),  # noqa: E501
            ).where(UsageLog.created_at >= since, UsageLog.user_id.is_(None) | (UsageLog.user_id == user_id))  # noqa: E501
        )
    ).one()
    return {"calls": row[0], "tokens": int(row[1]), "cost_usd": float(row[2]), "embed_calls": row[3]}


async def eval_performance(db: AsyncSession, user: User, runs: int = 3) -> dict[str, Any]:
    ask, ev, costs, tokens = [], [], [], []
    for _ in range(runs):
        since = datetime.now(UTC)
        timings = await run_interview(db, user)
        usage = await usage_since(db, since, user.id)
        ask += timings["ask_ms"]
        ev += timings["eval_ms"]
        costs.append(usage["cost_usd"])
        tokens.append(usage["tokens"])
    return {
        "interviews": runs,
        "question_generation_ms": {"avg": round(statistics.fmean(ask)), "p95": round(p95(ask))},
        "answer_evaluation_ms": {"avg": round(statistics.fmean(ev)), "p95": round(p95(ev))},
        "tokens_per_interview": round(statistics.fmean(tokens)),
        "cost_usd_per_interview": round(statistics.fmean(costs), 5),
    }


async def eval_caching(db: AsyncSession, user: User) -> dict[str, Any]:
    """Run the same 4-question script twice: first with an empty cache, then warm."""
    out = {}
    for label in ("cold", "warm"):
        if label == "cold":
            cache.clear_memory()
            await db.execute(delete(interviewer.InterviewSession).where(interviewer.InterviewSession.user_id == user.id))  # noqa: E501
            await db.commit()
        cache.stats.update(hits=0, misses=0)
        since = datetime.now(UTC)
        timings = await run_interview(db, user)
        usage = await usage_since(db, since, user.id)
        total = cache.stats["hits"] + cache.stats["misses"]
        out[label] = {
            "embedding_api_calls": usage["embed_calls"],
            "cache_hit_rate": round(cache.stats["hits"] / total, 3) if total else 0.0,
            "avg_question_ms": round(statistics.fmean(timings["ask_ms"])),
        }
    cold, warm = out["cold"], out["warm"]
    out["embedding_calls_saved"] = cold["embedding_api_calls"] - warm["embedding_api_calls"]
    out["latency_change_pct"] = (
        round(100 * (warm["avg_question_ms"] - cold["avg_question_ms"]) / cold["avg_question_ms"], 1)
        if cold["avg_question_ms"]
        else 0.0
    )
    return out


# --- runner -------------------------------------------------------------------------------


async def eval_user(db: AsyncSession) -> User:
    user = await db.scalar(select(User).where(User.email == EVAL_EMAIL))
    if user is None:
        user = User(email=EVAL_EMAIL, full_name="Eval Runner", password_hash=hash_password(uuid.uuid4().hex))  # noqa: E501
        db.add(user)
        await db.commit()
    return user


def markdown(report: Report) -> str:
    s = report.sections
    lines = [f"Provider: `{report.provider}` · run {report.started[:16]} UTC", ""]
    if "retrieval" in s:
        lines += ["| Retrieval (notes) | Recall@5 | MRR |", "|---|---|---|"]
        for mode, m in s["retrieval"]["chunks"].items():
            lines.append(f"| {mode} | {m['recall_at_5']} | {m['mrr']} |")
        lines.append("")
    if "repeat" in s:
        r = s["repeat"]
        lines += [
            "| Repeat rate over 5 sessions | Rate |", "|---|---|",
            f"| without already-asked filter | {r['without_filter']['repeat_rate']} |",
            f"| with filter | {r['with_filter']['repeat_rate']} |", "",
        ]  # fmt: skip
    if "scoring" in s and "spearman" in s["scoring"]:
        sc = s["scoring"]
        lines += [
            "| Scoring vs reference labels (AI-written, not human) | Value |", "|---|---|",
            f"| Spearman correlation ({sc['answers']} answers) | {sc['spearman']} |",
            f"| Mean absolute error (0-10) | {sc['mae']} |",
            f"| Std dev over 3 runs | {sc['mean_std_dev_3_runs']} |", "",
        ]  # fmt: skip
    if "performance" in s:
        p = s["performance"]
        lines += [
            "| Performance | Value |", "|---|---|",
            f"| Question generation avg / p95 | {p['question_generation_ms']['avg']} / {p['question_generation_ms']['p95']} ms |",  # noqa: E501
            f"| Answer evaluation avg / p95 | {p['answer_evaluation_ms']['avg']} / {p['answer_evaluation_ms']['p95']} ms |",  # noqa: E501
            f"| Tokens per interview | {p['tokens_per_interview']} |",
            f"| Cost per interview | ${p['cost_usd_per_interview']} |", "",
        ]  # fmt: skip
    if "caching" in s:
        c = s["caching"]
        lines += [
            "| Caching (same interview, cold vs warm) | Cold | Warm |", "|---|---|---|",
            f"| Embedding API calls | {c['cold']['embedding_api_calls']} | {c['warm']['embedding_api_calls']} |",  # noqa: E501
            f"| Cache hit rate | {c['cold']['cache_hit_rate']} | {c['warm']['cache_hit_rate']} |",
            f"| Avg question latency | {c['cold']['avg_question_ms']} ms | {c['warm']['avg_question_ms']} ms |",  # noqa: E501
            "",
        ]  # fmt: skip
    return "\n".join(lines)


async def main(sections: list[str]) -> None:
    provider = get_settings().llm_provider
    out_dir = EVAL_DIR / "results" / ("fake" if provider == "fake" else "")
    out_dir.mkdir(parents=True, exist_ok=True)
    report = Report(provider=provider)
    async with get_sessionmaker()() as db:
        user = await eval_user(db)
        if "retrieval" in sections:
            report.sections["retrieval"] = await eval_retrieval(db)
        if "repeat" in sections:
            report.sections["repeat"] = await eval_repeat_rate(db, user)
        if "scoring" in sections:
            report.sections["scoring"] = await eval_scoring(db, user)
        if "performance" in sections:
            report.sections["performance"] = await eval_performance(db, user)
        if "caching" in sections:
            report.sections["caching"] = await eval_caching(db, user)
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    payload = {"provider": report.provider, "started": report.started, **report.sections}
    (out_dir / f"{stamp}.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    (out_dir / "latest.md").write_text(markdown(report) + "\n", encoding="utf-8")
    print(markdown(report))
    if provider == "fake":
        print("\nFAKE provider: these numbers only test the pipeline. Do not quote them.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--sections", default="retrieval,repeat,performance,caching,scoring")
    args = parser.parse_args()
    chosen = [s.strip() for s in args.sections.split(",") if s.strip()]
    if sys.platform == "win32":
        asyncio.run(main(chosen), loop_factory=asyncio.SelectorEventLoop)
    else:
        asyncio.run(main(chosen))
