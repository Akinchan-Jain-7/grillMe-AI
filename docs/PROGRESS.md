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
| 7 | Hardening + e2e | `phase-7-hardening` | ✅ merged (#43), `v0.7.0` |
| 8 | Evaluation | `phase-8-results` | ✅ merged (#49, #54), `v0.8.0` |
| 9 | Production deployment + polish | `phase-9-production` | ✅ deployed, `v1.0.0` |

**Plan change (D6):** the owner decided to deploy only in Phase 9. Phases 1 and 5 are "done"
when they work on the local Docker Compose stack.

## Phase 9 — Production deployment + polish

**Done when:** live URL works with the demo login, `v1.0.0` tagged, resume bullets from real numbers.

### Plan

- [x] `client/vercel.json` (SPA rewrite, caching, security headers, CSP)
- [x] CI `deploy-smoke` job (polls `/health` after pushes to main once `API_URL` is set)
- [x] `docs/deployment.md` (accounts, env vars, OpenAI budget, seeding Supabase)
- [x] Stretch: shareable read-only report links; light/dark/system theme toggle (D21)
- [x] README recruiter-first, architecture diagrams, `INTERVIEW_GUIDE.md`, `learn/phase-9.md`
- [x] Live voice interview, requested by the owner (`feature-live-interview`, D23):
  - [x] Server: live mode (quick reactions, scoring at the end), interviewer voice, `GET /speech`
  - [x] Client: live room (avatar, speaks, listens, moves on by itself), format choice on setup
  - [x] Tests with the fake provider + stubbed OpenAI path; browser journey with a fake microphone
  - [x] Checked with the real OpenAI voice (one full 2-question interview, 6 turns, local stack):
        reply starts 5.3-6.6 s after the answer is sent; scoring 6 answers took 14 s; USD 0.046 logged
        (transcription not included). Voice is streamed, so it starts in about 2 s instead of 5-8 s
- [x] **Owner:** create Supabase, Render, Vercel accounts (deployment.md sections 2-4)
- [x] Deploy, ingest + seed on Supabase, set `API_URL` variable, narrow the Vercel CSP to the Render URL
- [x] Demo GIF + live link in README, real results (Phase 8), tag `v1.0.0`
- [x] Live checks: health, readiness, CORS, 401 without login, demo login, dashboard, history, practice,
      setup, report
- [x] A real AI interview with a follow-up and scores ran on the live site (2026-12-03)
- [x] Demo account can't take uploads (D25), new screenshots, README polish, link preview image

## Phase 8 — Evaluation

**Done when:** the results tables contain real numbers.

### Plan

- [x] `eval/run_eval.py`: retrieval (Recall@5, MRR per mode), repeat rate, scoring reliability (Spearman, MAE, std dev over 3 runs), performance (avg/p95, tokens, cost), caching (cold vs warm)
- [x] Labelling sheet: `eval/answers_labeled.json` (30 answers, strong/partial/weak per question, one injection attempt)
- [x] Dry run with the fake provider: every section runs end to end (numbers not quoted; D20)
- [x] Reference scores for the 30 answers (owner chose not to label; written by the AI assistant and disclosed, D22)
- [x] Owner added an OpenAI key (local `.env`, never committed) and credits
- [x] Real runs on a separate `grillme_eval` database: all sections; results in `eval/results/` (cost USD 0.48)
- [x] README results table filled; question bank switched to vector-only, notes keep hybrid + MMR (D22)
- [x] Fixed from the real run: reasoning-effort setting + 60 s timeout; embedding model in the content hash
- [x] PR, merge, tag `v0.8.0`

### Decisions with trade-offs

- **Fake vs real numbers:** fake runs only validate the pipeline and are git-ignored (D20).

## Phase 7 — Hardening + e2e ✅

Merged in #43, tagged `v0.7.0`.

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

- Phases 0-7 merged (`v0.0.0` - `v0.7.0`); Phase 8 tooling merged (#49).
- Phase 9 polish built and verified (server + client suites, 5 e2e journeys, shared-report page
  checked in the browser).

## Known issues

- Ports 5432/6379 on the owner's laptop are used by another project, so GrillMe defaults to
  5433 (Postgres) and 6380 (Redis). Override with `POSTGRES_PORT` / `REDIS_PORT` in `.env`.
- On Windows, the test suite needs the compose Postgres running (`docker compose up -d db`).

## Next steps

1. **Before 2026-12-11:** replace `gpt-5-mini` (OpenAI shuts it down that day, D24), then re-run the
   evaluation and update the README numbers. Needs the owner's OK for the API cost.
2. **Owner:** set a monthly OpenAI budget, and reset the live demo data (`scripts/seed_demo.py`).
3. Optional: SMTP for password-reset emails; shorten the live pause (transcribe while talking).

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
