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

This starts the whole stack: the web app at **http://127.0.0.1:5173**, the API (Swagger UI at
http://127.0.0.1:8000/docs), Postgres + pgvector (`127.0.0.1:5433`) and Mailpit (inbox at
http://127.0.0.1:8025). Load the knowledge base once:

```powershell
docker compose exec server python -m scripts.ingest
docker compose exec server python -m scripts.seed_demo
```

Click **Try the demo** on the landing page to explore a pre-filled account, or sign up in the web app, upload a resume, paste a job description and start an interview.
Everything runs with the free `fake` AI provider unless you set `LLM_PROVIDER=openai`.

## Screenshots

| Dashboard | Match and skill gaps |
|---|---|
| ![Dashboard](docs/assets/dashboard.jpg) | ![Setup and match](docs/assets/setup-match.jpg) |

| Report | Admin |
|---|---|
| ![Report](docs/assets/report.jpg) | ![Admin](docs/assets/admin.jpg) |

## Project docs

- [Progress and plan](docs/PROGRESS.md)
- [Design decisions](docs/decisions.md)
- [Architecture](docs/architecture.md) · [Database](docs/database.md) · [API](docs/api.md)
- [Study guides per phase](docs/learn/)

## License

[MIT](LICENSE)
