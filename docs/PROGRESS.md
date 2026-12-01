# Progress

Source of truth for where the build is. Updated at the end of every session.

## Phase table

| Phase | Name | Branch | Status |
|---|---|---|---|
| 0 | Foundation | `phase-0-foundation` | ✅ merged (#14), `v0.0.0` |
| 1 | Backend core + auth + system basics | `phase-1-backend-core` | ✅ merged (#15), `v0.1.0` |
| 2 | Knowledge base + hybrid retrieval | `phase-2-retrieval` | ✅ merged (#20), `v0.2.0` |
| 3 | Resume/JD parsing + match | `phase-3-parsing-match` | ✅ merged (#25), `v0.3.0` |
| 4 | Interviewer agent + evaluator | `phase-4-interviewer` | 🟡 PR open |
| 5 | Frontend core + MVP (local) | `phase-5-frontend-mvp` | ⚪ not started |
| 6 | Voice, practice, dashboard, settings, admin | `phase-6-features` | ⚪ not started |
| 7 | Hardening + e2e | `phase-7-hardening` | ⚪ not started |
| 8 | Evaluation | `phase-8-evaluation` | ⚪ not started |
| 9 | Production deployment + polish | `phase-9-production` | ⚪ not started |

**Plan change (D6):** the owner decided to deploy only in Phase 9. Phases 1 and 5 are "done"
when they work on the local Docker Compose stack.

## Phase 4 — Interviewer agent + evaluator

**Done when:** a full interview runs end to end via the API with the fake provider.

### Plan

- [x] LangGraph graph: plan → prepare_question; evaluate → decide → prepare_question | finish
- [x] State persisted in `interview_sessions.state` in the same transaction; refresh re-sends the open question
- [x] Plan: preset/type mix, JD gaps first, weak topics, 1-2 resume projects × deep-dive angles, difficulty curve; cached 24 h
- [x] Questions: unseen bank question via hybrid retrieval (7-day + in-session exclusion) + 2 notes for citations
- [x] SSE stream (`token`, `question`, `done`, `error`, `ping` every 15 s)
- [x] Evaluator: clamped rubric, fixed weights (HR weighs STAR structure), hint −1, skip 0, citations filtered
- [x] Follow-ups: overall < 6 and < 2 follow-ups per item
- [x] Mastery updates (SM-2) and end-of-session report
- [x] Row lock → 409 on double answer; idempotent finish; daily limit (IST) → 429
- [x] Tests: decide table, planning, evaluator clamping + injection, SM-2, full preset interview, concurrency, refresh, hint/skip, deep-dive, limits, AI error event (97% coverage)
- [x] Verified in the container: ingest inside the image, stream → answer → evaluation
- [x] Docs: decisions D14-D15 (incl. scalability notes), `learn/phase-4.md`, `api.md`
- [ ] PR green, squash-merge, tag `v0.4.0`

### Decisions with trade-offs

- **Agent state:** LangGraph checkpointer vs JSON in the session row. Picked the row (one source of truth).
- **Streaming:** inside a graph node vs outside the graph. Picked outside (simpler nodes, resumable).
- **Transport:** WebSocket vs SSE. Picked SSE (one-way is enough).

## Phase 3 — Resume/JD parsing + match ✅

Merged in #25, tagged `v0.3.0`.

## Phase 2 — Knowledge base + hybrid retrieval ✅

Merged in #20, tagged `v0.2.0`. Owner chose to review the notes later (edit `server/knowledge/*` and re-run ingest).

## Phase 1 — Backend core + auth + system basics ✅

Merged in #15 and tagged `v0.1.0`. Register/login work in `/docs` locally; deploy moved to Phase 9 (D6).

## What's done

- Phases 0-3 merged (`v0.0.0` - `v0.3.0`).
- Phase 4 built and verified locally: all tests pass (97% coverage), ruff + mypy clean, a full
  interview runs through the API and in the container.

## Known issues

- Ports 5432/6379 on the owner's laptop are used by another project, so GrillMe defaults to
  5433 (Postgres) and 6380 (Redis). Override with `POSTGRES_PORT` / `REDIS_PORT` in `.env`.
- On Windows, the test suite needs the compose Postgres running (`docker compose up -d db`).

## Next steps

1. Merge the Phase 4 PR on green CI, tag `v0.4.0`.
2. Phase 5 on `phase-5-frontend-mvp`: React + TS (Vite, Tailwind, shadcn/ui), landing, auth
   pages with token refresh, app shell, setup page (upload, JD, match ring, presets), interview
   room (SSE, text answers, hint/skip, feedback cards), report page, generated API client
   (`scripts/export_openapi.py` → `client/openapi.json` → `schema.d.ts`), client in compose + CI.
   Done when the full journey works on the local stack (deploy moved to Phase 9, D6).

## Run locally (PowerShell)

```powershell
git checkout main
git pull
Copy-Item .env.example .env   # first time only
docker compose up --build     # API docs: http://127.0.0.1:8000/docs, Mailpit: http://127.0.0.1:8025
docker compose exec server python -m scripts.ingest   # load the knowledge base (first time)
```

Load the knowledge base (from `server/`, with the stack running; free with `LLM_PROVIDER=fake`):

```powershell
uv run alembic upgrade head
uv run python -m scripts.ingest
```

Server checks (from `server/`, needs `docker compose up -d db`):

```powershell
uv sync
uv run ruff check .
uv run mypy app tests scripts
uv run pytest --cov=app
```
