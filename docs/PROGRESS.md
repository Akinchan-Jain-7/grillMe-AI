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
| 5 | Frontend core + MVP (local) | `phase-5-frontend-mvp` | 🟡 PR open |
| 6 | Voice, practice, dashboard, settings, admin | `phase-6-features` | ⚪ not started |
| 7 | Hardening + e2e | `phase-7-hardening` | ⚪ not started |
| 8 | Evaluation | `phase-8-evaluation` | ⚪ not started |
| 9 | Production deployment + polish | `phase-9-production` | ⚪ not started |

**Plan change (D6):** the owner decided to deploy only in Phase 9. Phases 1 and 5 are "done"
when they work on the local Docker Compose stack.

## Phase 5 — Frontend core + MVP (local)

**Done when:** the full journey (sign up → upload resume + JD → interview → report) works on the
local stack (live deploy moved to Phase 9, D6).

### Plan

- [x] Vite 8 + React 19 + TypeScript 5.9 strict, Tailwind 4, TanStack Query, React Router 8 (D17)
- [x] Generated API client (`export_openapi.py` → `openapi.json` → `schema.d.ts`), refresh-on-401, single-flight refresh, SSE reader
- [x] Design system: tokens (light/dark), Inter, button/card/inputs/badge/dialog/states, ScoreRing, SkillChip, Timer
- [x] Pages: landing, register/login/forgot/reset, dashboard, setup (upload, JD, match ring, presets), interview room, report
- [x] Server: `GET /interviews/presets`
- [x] Client container (nginx, CSP, SPA fallback) + compose service
- [x] CI: `client` job (ESLint type-aware, Prettier, tsc, Vitest, build) + `api-types` drift job; compose smoke hits the web app
- [x] Verified in the browser: register → upload → JD → match 57 → HR interview → hint → answer → feedback → end → report; no horizontal overflow at 375 px; served by the container with CSP and no violations
- [x] Docs: D16-D17, `learn/phase-5.md`, README quick start + screenshots
- [ ] PR green, squash-merge, tag `v0.5.0`

### Decisions with trade-offs

- **Token storage:** memory + localStorage refresh (rotation) vs httpOnly cookie (needs shared domain). D16.
- **State:** TanStack Query for server state vs a global store. Picked Query.

## Phase 4 — Interviewer agent + evaluator ✅

Merged in #30, tagged `v0.4.0`.

## Phase 3 — Resume/JD parsing + match ✅

Merged in #25, tagged `v0.3.0`.

## Phase 2 — Knowledge base + hybrid retrieval ✅

Merged in #20, tagged `v0.2.0`. Owner chose to review the notes later (edit `server/knowledge/*` and re-run ingest).

## Phase 1 — Backend core + auth + system basics ✅

Merged in #15 and tagged `v0.1.0`. Register/login work in `/docs` locally; deploy moved to Phase 9 (D6).

## What's done

- Phases 0-4 merged (`v0.0.0` - `v0.4.0`).
- Phase 5 built and verified: server tests pass, client lint/types/tests/build pass, the full
  journey works in the browser against the Docker stack.

## Known issues

- Ports 5432/6379 on the owner's laptop are used by another project, so GrillMe defaults to
  5433 (Postgres) and 6380 (Redis). Override with `POSTGRES_PORT` / `REDIS_PORT` in `.env`.
- On Windows, the test suite needs the compose Postgres running (`docker compose up -d db`).

## Next steps

1. Merge the Phase 5 PR on green CI, tag `v0.5.0`.
2. Phase 6 on `phase-6-features`: voice answers (MediaRecorder → `/answer-audio`), practice mode
   (`/practice/today`, SM-2 daily set), history page, dashboard charts (`/dashboard`), settings
   (profile, password, export, delete with typed confirmation), admin usage page + re-ingest,
   `scripts/seed_demo.py` + "Try demo".

## Run locally (PowerShell)

```powershell
git checkout main
git pull
Copy-Item .env.example .env   # first time only
docker compose up --build     # app: http://127.0.0.1:5173, API docs: :8000/docs, Mailpit: :8025
docker compose exec server python -m scripts.ingest   # load the knowledge base (first time)
```

Load the knowledge base (from `server/`, with the stack running; free with `LLM_PROVIDER=fake`):

```powershell
uv run alembic upgrade head
uv run python -m scripts.ingest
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
