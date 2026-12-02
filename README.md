# 🔥 GrillMe AI

**The AI interviewer that grills you on your own resume.**

[![CI](https://github.com/Akinchan-Jain-7/grillMe-AI/actions/workflows/ci.yml/badge.svg)](https://github.com/Akinchan-Jain-7/grillMe-AI/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

![GrillMe AI dashboard](docs/assets/dashboard.jpg)

Upload your resume and a job description. GrillMe shows how well you match and which skills are
missing, then an AI interviewer **grills you on your own projects** ("Why Postgres over MongoDB
in CampusCart? What breaks at 10x users?"), probes shallow answers with follow-ups like a real
interviewer, scores every answer against a rubric with an ideal-answer outline that cites its
sources, and turns the session into a report and a daily practice plan.

**Live demo:** TBD (deployed in Phase 9) · one-click **Try the demo**, no sign-up.

## Features

- **Resume + JD match:** PDF/DOCX parsing into skills and projects, a 0-100 match score and a
  skill-gap report with what to focus on.
- **Mock interviews:** presets (SDE-1 product company, service company, AI/ML engineer, data
  analyst, HR round) or a custom round: technical, HR, mixed or **project deep-dive**.
- **A real interviewer:** questions grounded in your projects, the JD's gaps and a curated
  knowledge base (RAG), streamed live; up to two follow-ups when an answer is shallow.
- **Answer by text or voice**, with a timer, one hint (−1) or skip.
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

Every number comes from [`eval/run_eval.py`](eval/run_eval.py) with the real provider. Runs with
the free fake provider only test the pipeline and are never quoted.

| Metric | Value |
|---|---|
| Retrieval Recall@5 / MRR, hybrid + MMR vs vector-only (50 queries) | TBD (measured in Phase 8) |
| Question repeat rate over 5 sessions, with vs without the 7-day filter | TBD (measured in Phase 8) |
| AI score vs human labels: Spearman / MAE (30 answers) | TBD (measured in Phase 8) |
| Scoring consistency: std dev over 3 runs | TBD (measured in Phase 8) |
| Question generation / answer evaluation latency (avg, p95) | TBD (measured in Phase 8) |
| Tokens and cost per full interview | TBD (measured in Phase 8) |
| Caching: embedding calls saved and hit rate, cold vs warm | TBD (measured in Phase 8) |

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

## Screenshots

| Match and skill gaps | Interview room |
|---|---|
| ![Setup and match](docs/assets/setup-match.jpg) | ![Interview](docs/assets/interview.jpg) |

| Report | Admin |
|---|---|
| ![Report](docs/assets/report.jpg) | ![Admin](docs/assets/admin.jpg) |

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
  caching, concurrency. Coverage gate 90% (currently 97%).
- **Client:** Vitest + Testing Library for components and helpers.
- **End to end:** Playwright against the Docker stack: interview journey, practice, account
  deletion, axe accessibility (WCAG A/AA) and responsive checks at 375/768/1280 px.
- **CI:** lint, format, types, tests, e2e, API-type drift, Docker builds and gitleaks on every PR.

## Limitations

- Free hosting sleeps when idle, so the first request can take up to a minute (the app says so).
- Scanned (image-only) PDFs aren't supported (no OCR).
- The 2-minute voice limit is enforced in the browser; the server caps size, not duration.
- Scores are guidance from an AI, calibrated against one person's labels.

## Future work

Code-execution sandbox for coding rounds, video interviews, a cross-encoder reranker if the eval
shows a gain, a worker queue for transcription, Google sign-in, multi-language support, mobile apps.

## License

[MIT](LICENSE)
