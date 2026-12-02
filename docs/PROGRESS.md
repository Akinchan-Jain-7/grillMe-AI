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
| 6 | Voice, practice, dashboard, settings, admin | `phase-6-features` | 🟡 PR open |
| 7 | Hardening + e2e | `phase-7-hardening` | ⚪ not started |
| 8 | Evaluation | `phase-8-evaluation` | ⚪ not started |
| 9 | Production deployment + polish | `phase-9-production` | ⚪ not started |

**Plan change (D6):** the owner decided to deploy only in Phase 9. Phases 1 and 5 are "done"
when they work on the local Docker Compose stack.

## Phase 6 — Voice, practice, dashboard, settings, admin

**Done when:** every screen in §10 works with loading/empty/error states.

### Plan

- [x] `practice_attempts` table + migration (D18); 7-day exclusion covers practice too
- [x] Practice: daily set (due/weakest topics, cached until midnight IST, survives cache loss), answer → evaluator → SM-2
- [x] Voice: `/interviews/{id}/answer-audio` (magic bytes, 10 MB, in-memory transcription, 10/min) + MediaRecorder button (2 min)
- [x] Dashboard API (trend, mastery, week count, streak) + charts
- [x] History page (paginated table)
- [x] Settings: profile, password, export JSON, delete with typed confirmation (demo account locked)
- [x] Admin: usage per day/feature + re-ingest; admin-only nav and route guard
- [x] `scripts/seed_demo.py` (admin + demo with 3 sessions, match, mastery; resets on re-run; no AI cost) + `POST /auth/demo` + "Try demo"
- [x] Report: "Practice weak topics" button
- [x] Tests: practice rules, voice validation + flow, dashboard, streak, admin, demo login/limits/seed, ownership rows; client Vitest for the recorder
- [x] Browser check on the Docker stack: Try demo → dashboard → practice answer → history → settings (locked) → admin hidden; admin login → usage charts
- [x] Bug found in the browser check and fixed with a test: `.local` seed emails failed login validation
- [x] Docs: D18, `learn/phase-6.md`, `api.md`, README
- [ ] PR green, squash-merge, tag `v0.6.0`

### Decisions with trade-offs

- **Practice storage:** new table vs reuse interview sessions. Picked a small table (D18).
- **Demo login:** shared password in the client vs a demo-login endpoint. Picked the endpoint.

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

- Phases 0-5 merged (`v0.0.0` - `v0.5.0`).
- Phase 6 built and verified: server tests pass (97% coverage), client lint/types/17 tests/build
  pass, every new screen checked in the browser against the Docker stack.

## Known issues

- Ports 5432/6379 on the owner's laptop are used by another project, so GrillMe defaults to
  5433 (Postgres) and 6380 (Redis). Override with `POSTGRES_PORT` / `REDIS_PORT` in `.env`.
- On Windows, the test suite needs the compose Postgres running (`docker compose up -d db`).

## Next steps

1. Merge the Phase 6 PR on green CI, tag `v0.6.0`.
2. Phase 7 on `phase-7-hardening`: Playwright journeys in CI (register → upload → match →
   interview → report; practice; delete account) with the fake provider, resilience review
   (timeouts, retries, error UX, cold start), security review against §4, coverage thresholds,
   accessibility pass (axe), responsive checks at 375/768/1280.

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
