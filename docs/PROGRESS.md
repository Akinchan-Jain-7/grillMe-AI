# Progress

Source of truth for where the build is. Updated at the end of every session.

## Phase table

| Phase | Name | Branch | Status |
|---|---|---|---|
| 0 | Foundation | `phase-0-foundation` | ✅ merged (#14), `v0.0.0` |
| 1 | Backend core + auth + system basics | `phase-1-backend-core` | 🟡 PR open |
| 2 | Knowledge base + hybrid retrieval | `phase-2-retrieval` | ⚪ not started |
| 3 | Resume/JD parsing + match | `phase-3-parsing-match` | ⚪ not started |
| 4 | Interviewer agent + evaluator | `phase-4-interviewer` | ⚪ not started |
| 5 | Frontend core + MVP (local) | `phase-5-frontend-mvp` | ⚪ not started |
| 6 | Voice, practice, dashboard, settings, admin | `phase-6-features` | ⚪ not started |
| 7 | Hardening + e2e | `phase-7-hardening` | ⚪ not started |
| 8 | Evaluation | `phase-8-evaluation` | ⚪ not started |
| 9 | Production deployment + polish | `phase-9-production` | ⚪ not started |

**Plan change (D6):** the owner decided to deploy only in Phase 9. Phases 1 and 5 are "done"
when they work on the local Docker Compose stack.

## Phase 1 — Backend core + auth + system basics

**Done when:** I can register/login in `/docs` **locally** (deploy moved to Phase 9) and CI is green.

### Plan

- [x] `server/` uv project (`grillme-api`), ruff + mypy (strict) + pytest config
- [x] `config.py` (env settings, refuses placeholder/weak JWT secret in prod)
- [x] `db.py` (async engine, psycopg 3, prepared statements off for PgBouncer) + `models.py` (all 12 tables)
- [x] Alembic initial migration: `vector` extension, CHECK/UNIQUE/FK, HNSW + GIN indexes; upgrade/downgrade/check verified
- [x] `security.py`: argon2id, HS256-pinned JWTs, single-use refresh rotation + reuse detection, reset tokens
- [x] `deps.py`: `get_db`, `current_user` (DB reload), `require_admin`, pagination, rate limits
- [x] `middleware.py`: request id, JSON logs, security headers, body size limit
- [x] Routes: auth (register, login, refresh, logout, forgot/reset), users (me, patch, password, export, delete), system (health, ready)
- [x] Services: `llm.py` (openai | fake, retries + jitter, usage/cost logging, embedding cache), `speech.py`, `cache.py`, `mail.py`
- [x] Tests against real Postgres: auth, ownership matrix, rate limits, middleware, cache, provider (fake + stubbed openai path)
- [x] Dockerfile (multi-stage, non-root, healthcheck) + `server` in compose
- [x] CI: server lint/format/types/migration check/tests/coverage gate + image build + compose smoke
- [x] Docs: decisions D6-D9, `database.md` (ER diagram), `api.md`, `architecture.md`, `learn/phase-1.md`
- [ ] PR green, squash-merge, tag `v0.1.0`

### Decisions with trade-offs

- **Rate limiting library:** slowapi decorators vs `limits` in dependencies vs hand-written
  Redis counters. Picked `limits` in dependencies (needs per-email and per-user keys; D7).
- **Test isolation:** transaction rollback per test vs truncate after each test. Picked
  truncate: app code commits, and it's easy to explain.
- **Usage logging transaction:** same session as the request vs its own short session. Picked
  its own session so usage is recorded even if the request later fails.

## What's done

- Phase 0 merged and tagged `v0.0.0`.
- Phase 1 built and verified locally:
  - `uv run pytest`: all tests pass, 95% total coverage, 94% on `services/`.
  - `ruff check`, `ruff format --check`, `mypy --strict` clean.
  - `docker compose up --build --wait`: db, mailpit and server healthy; `/health` and
    `/ready` OK; register → login → `/users/me` → forgot-password (email visible in Mailpit).

## Known issues

- Ports 5432/6379 on the owner's laptop are used by another project, so GrillMe defaults to
  5433 (Postgres) and 6380 (Redis). Override with `POSTGRES_PORT` / `REDIS_PORT` in `.env`.
- On Windows, the test suite needs the compose Postgres running (`docker compose up -d db`).

## Next steps

1. Merge the Phase 1 PR on green CI, tag `v0.1.0`.
2. Phase 2 on `phase-2-retrieval`: knowledge notes + `questions.json` + `presets.json`,
   `scripts/ingest.py` (hash-based upserts, `kb_version`), `services/retriever.py`
   (vector + FTS + RRF + MMR + filters + cache), `eval/retrieval_set.json` draft, tests.
3. Phase 2 ends with a hard stop: the owner reviews the generated knowledge-base notes.

## Run locally (PowerShell)

```powershell
git checkout main
git pull
Copy-Item .env.example .env   # first time only
docker compose up --build     # API docs: http://127.0.0.1:8000/docs, Mailpit: http://127.0.0.1:8025
```

Server checks (from `server/`, needs `docker compose up -d db`):

```powershell
uv sync
uv run ruff check .
uv run mypy app tests
uv run pytest --cov=app
```
