# 🔥 GrillMe AI

**The AI interviewer that grills you on your own resume.**

[![CI](https://github.com/Akinchan-Jain-7/grillMe-AI/actions/workflows/ci.yml/badge.svg)](https://github.com/Akinchan-Jain-7/grillMe-AI/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

> 🚧 Work in progress. Current phase and plan: [docs/PROGRESS.md](docs/PROGRESS.md).

GrillMe AI is a web app for students and job seekers. Upload your resume, paste a job
description, and an AI interviewer asks you questions grounded in **your own projects**, the
**skill gaps** for that job, and a curated knowledge base (RAG). It follows up when an answer
is shallow, scores every answer against a rubric, and turns the session into a report with
what to study next.

## Features (planned)

- Resume + job description → match score and skill-gap report
- Mock interviews: Technical / HR / Mixed / **Project deep-dive**, with presets
- Interviewer agent (LangGraph) with follow-up questions, streamed live over SSE
- Text or voice answers, hints, skips, per-question timer
- Rubric scoring with an ideal-answer outline that cites the notes
- Session reports, daily practice with spaced repetition, progress dashboard

## Results

All numbers come from `eval/run_eval.py`. None are measured yet.

| Metric | Value |
|---|---|
| Retrieval Recall@5 (hybrid + MMR) | TBD (measured in Phase 8) |
| Evaluator vs human scores (Spearman) | TBD (measured in Phase 8) |
| Cost per full interview | TBD (measured in Phase 8) |

## Tech stack

FastAPI · Pydantic v2 · SQLAlchemy 2 (async) · PostgreSQL + pgvector · Alembic · LangGraph ·
OpenAI (behind a provider interface with a free `fake` provider) · Redis (optional) ·
React + TypeScript + Vite · Tailwind · shadcn/ui · TanStack Query · Docker · GitHub Actions.

## Quick start (local)

Needs Docker Desktop. Commands are PowerShell.

```powershell
git clone https://github.com/Akinchan-Jain-7/grillMe-AI.git
cd grillMe-AI
Copy-Item .env.example .env
docker compose up --build
```

This starts Postgres + pgvector (`127.0.0.1:5433`), Mailpit (inbox at
http://127.0.0.1:8025) and the API, which runs its migrations on start. Open
**http://127.0.0.1:8000/docs** to register, log in and try the endpoints. Add
`--profile redis` to also start Redis on `127.0.0.1:6380`. The web app joins in Phase 5.

## Project docs

- [Progress and plan](docs/PROGRESS.md)
- [Design decisions](docs/decisions.md)
- [Architecture](docs/architecture.md) · [Database](docs/database.md) · [API](docs/api.md)
- [Study guides per phase](docs/learn/)

## License

[MIT](LICENSE)
