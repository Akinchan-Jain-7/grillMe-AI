# Progress

Source of truth for where the build is. Updated at the end of every session.

## Phase table

| Phase | Name | Branch | Status |
|---|---|---|---|
| 0 | Foundation | `phase-0-foundation` | ✅ merged (#14), `v0.0.0` |
| 1 | Backend core + auth + system basics | `phase-1-backend-core` | ✅ merged (#15), `v0.1.0` |
| 2 | Knowledge base + hybrid retrieval | `phase-2-retrieval` | ✅ merged (#20), `v0.2.0` |
| 3 | Resume/JD parsing + match | `phase-3-parsing-match` | ✅ merged (#25), `v0.3.0` |
| 4 | Interviewer agent + evaluator | `phase-4-interviewer` | ✅ merged (#30), `v0.4.0` |
| 5 | Frontend core + MVP (local) | `phase-5-frontend-mvp` | ✅ merged (#35), `v0.5.0` |
| 6 | Voice, practice, dashboard, settings, admin | `phase-6-features` | ✅ merged (#41), `v0.6.0` |
| 7 | Hardening + e2e | `phase-7-hardening` | 🟡 PR open |
| 8 | Evaluation | `phase-8-evaluation` | ⚪ not started |
| 9 | Production deployment + polish | `phase-9-production` | ⚪ not started |

**Plan change (D6):** the owner decided to deploy only in Phase 9. Phases 1 and 5 are "done"
when they work on the local Docker Compose stack.

## Phase 7 — Hardening + e2e

**Done when:** CI is fully green including e2e.

### Plan

- [x] Playwright + axe; journeys: interview end to end, practice (demo), delete account, accessibility, responsive
- [x] CI `e2e` job: compose stack, ingest, seed, Playwright (report uploaded on failure)
- [x] Fixed from findings: light-mode contrast (WCAG AA), header overflow at 375 px, delete-account redirect, export missing practice answers
- [x] Resilience: AI outage while scoring → 503 and the question stays open (test)
- [x] Security review against §4 with evidence per requirement (`learn/phase-7.md`)
- [x] Coverage gate: server ≥ 90% (services ≥ 80%)
- [x] Docs: D19, `learn/phase-7.md`
- [ ] PR green, squash-merge, tag `v0.7.0`

## Phase 6 — Voice, practice, dashboard, settings, admin ✅

Merged in #41, tagged `v0.6.0`.

## Phase 5 — Frontend core + MVP (local) ✅

Merged in #35, tagged `v0.5.0` (MVP milestone, local).

## Phase 4 — Interviewer agent + evaluator ✅

Merged in #30, tagged `v0.4.0`.

## Phase 3 — Resume/JD parsing + match ✅

Merged in #25, tagged `v0.3.0`.

## Phase 2 — Knowledge base + hybrid retrieval ✅

Merged in #20, tagged `v0.2.0`. Owner chose to review the notes later (edit `server/knowledge/*` and re-run ingest).

## Phase 1 — Backend core + auth + system basics ✅

Merged in #15 and tagged `v0.1.0`. Register/login work in `/docs` locally; deploy moved to Phase 9 (D6).

## What's done

- Phases 0-6 merged (`v0.0.0` - `v0.6.0`).
- Phase 7 built and verified: 5 Playwright journeys pass locally against the Docker stack; server
  and client suites pass.

## Known issues

- Ports 5432/6379 on the owner's laptop are used by another project, so GrillMe defaults to
  5433 (Postgres) and 6380 (Redis). Override with `POSTGRES_PORT` / `REDIS_PORT` in `.env`.
- On Windows, the test suite needs the compose Postgres running (`docker compose up -d db`).

## Next steps

1. Merge the Phase 7 PR on green CI (including e2e), tag `v0.7.0`.
2. Phase 8 (evaluation): build `eval/run_eval.py` and a labelling sheet for
   `eval/answers_labeled.json`. **Owner inputs needed:** label 30 answers, and add an
   `OPENAI_API_KEY` to the local `.env` for the real-provider runs (set a monthly spend limit).
   Retrieval and caching evals that don't need human labels run first.

## Run locally (PowerShell)

```powershell
git checkout main
git pull
Copy-Item .env.example .env   # first time only
docker compose up --build     # app: http://127.0.0.1:5173, API docs: :8000/docs, Mailpit: :8025
docker compose exec server python -m scripts.ingest     # load the knowledge base (first time)
docker compose exec server python -m scripts.seed_demo  # demo account (+ admin if ADMIN_PASSWORD is set)
```

Load the knowledge base (from `server/`, with the stack running; free with `LLM_PROVIDER=fake`):

```powershell
uv run alembic upgrade head
uv run python -m scripts.ingest
```

End-to-end tests (from `client/`, with the stack running, knowledge base ingested and demo seeded):

```powershell
npx playwright install chromium   # first time only
npm run e2e
```

Client checks (from `client/`):

```powershell
npm ci
npm run lint
npm run typecheck
npm test
npm run dev        # dev server on http://127.0.0.1:5173 (stop the compose client first)
```

After changing the API, regenerate the client types:

```powershell
cd server; uv run python -m scripts.export_openapi; cd ../client; npm run gen:api
```

Server checks (from `server/`, needs `docker compose up -d db`):

```powershell
uv sync
uv run ruff check .
uv run mypy app tests scripts
uv run pytest --cov=app
```
