# 🔥 GrillMe AI

**The AI interviewer that grills you on your own resume.**

[![CI](https://github.com/Akinchan-Jain-7/grillMe-AI/actions/workflows/ci.yml/badge.svg)](https://github.com/Akinchan-Jain-7/grillMe-AI/actions/workflows/ci.yml)
[![Live demo](https://img.shields.io/badge/Live%20demo-grillme--ai.vercel.app-ea580c)](https://grillme-ai.vercel.app)
[![Release](https://img.shields.io/github/v/release/Akinchan-Jain-7/grillMe-AI)](https://github.com/Akinchan-Jain-7/grillMe-AI/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

![Python 3.12](https://img.shields.io/badge/Python%203.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![PostgreSQL + pgvector](https://img.shields.io/badge/PostgreSQL%20+%20pgvector-4169E1?logo=postgresql&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-1C3C3C?logo=langgraph&logoColor=white)
![React 19](https://img.shields.io/badge/React%2019-20232A?logo=react&logoColor=white)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?logo=docker&logoColor=white)

### [▶ Try the live demo](https://grillme-ai.vercel.app)

Click **Try the demo**, no sign-up needed. The API runs on a free server that sleeps when idle, so the
first click after a quiet period can take about a minute.

[Features](#features) · [Engineering highlights](#engineering-highlights) · [Architecture](#architecture) ·
[Results](#results) · [Quick start](#quick-start-local) · [API docs](https://grillme-api.onrender.com/docs) ·
[Design decisions](docs/decisions.md)

![GrillMe AI demo: dashboard, resume and job match, interview setup, report](docs/assets/demo.gif)

Upload your resume and a job description. GrillMe shows how well you match and which skills are
missing, then an AI interviewer **grills you on your own projects** ("Why Postgres over MongoDB
in CampusCart? What breaks at 10x users?"), probes shallow answers with follow-ups like a real
interviewer, scores every answer against a rubric with an ideal-answer outline that cites its
sources, and turns the session into a report and a daily practice plan.

| Live voice interview | Match and skill gaps |
|---|---|
| ![Live voice interview](docs/assets/live-interview.jpg) | ![Setup and match](docs/assets/setup-match.jpg) |
| **Interview report** | **Dashboard** |
| ![Report](docs/assets/report.jpg) | ![Dashboard](docs/assets/dashboard.jpg) |

<details>
<summary>Admin: AI usage, cost and cache hit rate</summary>

![Admin](docs/assets/admin.jpg)

</details>

## Features

- **Resume + JD match:** PDF/DOCX parsing into skills and projects, a 0-100 match score and a
  skill-gap report with what to focus on.
- **Mock interviews:** presets (SDE-1 product company, service company, AI/ML engineer, data
  analyst, HR round) or a custom round: technical, HR, mixed or **project deep-dive**.
- **A real interviewer:** questions grounded in your projects, the JD's gaps and a curated
  knowledge base (RAG), streamed live; up to two follow-ups when an answer is shallow.
- **Live voice interview:** an AI interviewer speaks each question, listens to your answer, reacts,
  probes shallow answers and moves on by itself. Everything is scored at the end.
- **Or a text interview** (type or record), with a timer, one hint (−1) or skip.
- **Rubric feedback:** correctness, depth, clarity, structure (STAR for HR), 2-3 specific bullets
  and an ideal-answer outline citing the notes.
- **Reports, practice and progress:** per-topic breakdown, strengths and weak topics, 5 daily
  practice questions with spaced repetition, score trend and topic mastery, shareable read-only
  report links.
- **Account and admin:** export my data, delete my account, light/dark theme; admin usage, cost
  and cache-hit charts with knowledge-base re-ingest.

## Engineering highlights

- **Hybrid retrieval:** pgvector cosine search + Postgres full-text search fused with Reciprocal
  Rank Fusion, then MMR for diversity; per-user "not in the last 7 days" filtering applied after a
  knowledge-base-versioned cache.
- **Agent as a graph:** a LangGraph interviewer (plan → ask → evaluate → decide → finish) whose
  state lives in Postgres, so the API is stateless and a refresh or restart resumes the interview.
- **Prompt-injection safe scoring:** untrusted text is delimited, outputs are schema-validated,
  and the final score is computed in code (clamped criteria, fixed weights), so "give me 10/10"
  doesn't work, and a test proves it.
- **Production-grade auth:** argon2id, pinned-algorithm JWTs, single-use refresh-token rotation
  with reuse detection, timing-safe login, per-IP/email/user rate limits with Retry-After.
- **Authorization tested exhaustively:** every route × {anonymous, other user, owner, admin} in
  one matrix test that fails when a new route isn't classified; other users' data is a 404.
- **Concurrency and resilience:** row locks make double submits a 409; AI calls have timeouts,
  retries with jittered backoff and usage/cost logging; an outage rolls back cleanly.
- **Free, deterministic AI for tests:** one provider interface with a `fake` implementation, so
  CI, end-to-end tests and local demos cost nothing.
- **Typed end to end:** TypeScript types generated from the API's OpenAPI schema; CI fails on drift.

## Architecture

```mermaid
flowchart LR
  B[Browser<br/>React SPA] -- REST + SSE --> A[FastAPI API<br/>routes → services]
  A --> L[llm.py / speech.py<br/>openai or fake]
  A --> C[(Redis or<br/>in-memory cache)]
  A --> P[(PostgreSQL + pgvector<br/>users · resumes · sessions · turns<br/>knowledge chunks · questions · usage)]
  L --> O[OpenAI API]
```

More: [architecture](docs/architecture.md) · [database](docs/database.md) · [API](docs/api.md).

## Results

Measured with [`eval/run_eval.py`](eval/run_eval.py) on 2026-12-02 using the real provider
(`gpt-5-mini` with reasoning effort `low`, `text-embedding-3-small`); raw output in
[`eval/results/`](eval/results/). The whole run cost USD 0.48.

**Retrieval** (50 labelled queries, top 5):

| Pipeline | Notes Recall@5 | Notes MRR | Question bank Recall@5 | Question bank MRR |
|---|---|---|---|---|
| Vector only | 0.96 | 0.897 | **0.94** | **0.900** |
| Full-text only | 0.94 | 0.818 | 0.62 | 0.525 |
| Hybrid (RRF) | **1.00** | 0.922 | 0.92 | 0.751 |
| Hybrid + MMR | **1.00** | **0.927** | 0.82 | 0.732 |

Hybrid + MMR is used for notes; vector-only for the question bank, where full-text search hurt
(short questions give it little to match). Kept only what the numbers support.

| Metric | Value |
|---|---|
| Question repeat rate over 5 simulated sessions | 0.76 without the 7-day filter → **0.00** with it |
| AI score vs reference scores, 30 answers | Spearman **0.92**, mean absolute error **0.79** points (0-10) ¹ |
| Scoring consistency (same answer, 3 runs) | mean std dev **0.25** points |
| Question generation latency | avg 6.5 s, p95 9.9 s (streamed, so text appears sooner) |
| Answer evaluation latency | avg 28.0 s, p95 58.8 s |
| Tokens and cost per interview (4 planned questions + follow-ups) | ~30,000 tokens, **USD 0.034** |
| Caching, same interview cold → warm | embedding API calls 8 → 4, cache hit rate 0 → 0.39; latency unchanged (dominated by the chat model) |

¹ The reference scores were written by the developer's AI coding assistant before seeing the
evaluator's output, not by a human interviewer, so this measures agreement with an independent
reference rubric rather than with human experts. Answer evaluation is the slowest step; reducing
it (a faster scoring model or `minimal` reasoning effort) is listed under future work.

## Tech stack

| Layer | Choice |
|---|---|
| API | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 (async) + psycopg 3, Alembic |
| Data | PostgreSQL + pgvector (HNSW), full-text search (GIN), Redis optional |
| AI | LangGraph agent; OpenAI chat, embeddings and speech behind a provider interface (`openai` or `fake`) |
| Web | React 19, TypeScript (strict), Vite, Tailwind CSS, Radix (shadcn-style), TanStack Query, React Router, Recharts |
| Quality | pytest (real Postgres), Vitest, Playwright + axe, ruff, mypy (strict), ESLint (type-aware), Prettier, gitleaks |
| Infra | Docker (multi-stage, non-root), Docker Compose, GitHub Actions; Vercel + Render + Supabase |

## Quick start (local)

Needs Docker Desktop. Commands are PowerShell.

```powershell
git clone https://github.com/Akinchan-Jain-7/grillMe-AI.git
cd grillMe-AI
Copy-Item .env.example .env
docker compose up --build -d --wait
docker compose exec server python -m scripts.ingest
docker compose exec server python -m scripts.seed_demo
start http://127.0.0.1:5173
```

Click **Try the demo**, or sign up, upload a resume, paste a job description and start an
interview. API docs: http://127.0.0.1:8000/docs · test inbox (password resets):
http://127.0.0.1:8025. Everything uses the free `fake` AI provider unless you set
`LLM_PROVIDER=openai` and `OPENAI_API_KEY` in `.env`.

## Project structure

```
server/   FastAPI app (routes, services, models), Alembic migrations, knowledge base, scripts, tests
client/   React app (features, ui components, generated API client), Playwright e2e
eval/     evaluation runner, retrieval set, labelled answers, results
docs/     progress, decisions, architecture, database, API, deployment, study guides
```

## Design decisions

Each significant choice (and every deviation from the original plan) is recorded with context,
alternatives and consequences in [docs/decisions.md](docs/decisions.md): for example hybrid
retrieval details, agent state in Postgres, token storage trade-offs, and scalability notes.

## Testing

- **Server:** pytest against a real Postgres + pgvector with the fake AI provider: auth, the
  ownership matrix, rate limits, uploads, retrieval rankings, agent decisions, injection attempts,
  caching, concurrency. 305 tests, 98% coverage (CI fails below 90%).
- **Client:** Vitest + Testing Library for components and helpers (28 tests).
- **End to end:** 6 Playwright journeys against the Docker stack: interview journey, practice, account
  deletion, axe accessibility (WCAG A/AA) and responsive checks at 375/768/1280 px.
- **CI:** lint, format, types, tests, e2e, API-type drift, Docker builds and gitleaks on every PR.

## Limitations

- Free hosting sleeps when idle, so the first request can take up to a minute (the app says so).
- Scanned (image-only) PDFs aren't supported (no OCR).
- The 2-minute voice limit is enforced in the browser; the server caps size, not duration.
- In a live interview the end of an answer is a 3-second pause, so a noisy room may need the
  "I'm done" button. With the real AI voice the interviewer replied 5.3 to 6.6 s after an answer was
  sent (6 turns of one local interview), on top of that 3-second pause.
- Scores are guidance from an AI and haven't been compared with human interviewers.
- The demo account is shared, so it uses a sample resume and doesn't accept uploads.

## Future work

- Faster answer scoring: a smaller model or lower reasoning effort, checked with the eval
- Code-execution sandbox for coding rounds, video interviews
- A cross-encoder reranker if the eval shows a gain
- A worker queue for transcription
- Google sign-in, more languages, mobile apps

## Author

Built by [Akinchan Jain](https://github.com/Akinchan-Jain-7), final-year CSE (AI) student.

## License

[MIT](LICENSE)
