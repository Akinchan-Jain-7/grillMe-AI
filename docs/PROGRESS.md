# Progress

Source of truth for where the build is. Updated at the end of every session.

## Phase table

| Phase | Name | Branch | Status |
|---|---|---|---|
| 0 | Foundation | `phase-0-foundation` | ✅ merged (#14), `v0.0.0` |
| 1 | Backend core + auth + system basics | `phase-1-backend-core` | ✅ merged (#15), `v0.1.0` |
| 2 | Knowledge base + hybrid retrieval | `phase-2-retrieval` | ✅ merged (#20), `v0.2.0` |
| 3 | Resume/JD parsing + match | `phase-3-parsing-match` | 🟡 PR open |
| 4 | Interviewer agent + evaluator | `phase-4-interviewer` | ⚪ not started |
| 5 | Frontend core + MVP (local) | `phase-5-frontend-mvp` | ⚪ not started |
| 6 | Voice, practice, dashboard, settings, admin | `phase-6-features` | ⚪ not started |
| 7 | Hardening + e2e | `phase-7-hardening` | ⚪ not started |
| 8 | Evaluation | `phase-8-evaluation` | ⚪ not started |
| 9 | Production deployment + polish | `phase-9-production` | ⚪ not started |

**Plan change (D6):** the owner decided to deploy only in Phase 9. Phases 1 and 5 are "done"
when they work on the local Docker Compose stack.

## Phase 3 — Resume/JD parsing + match

**Done when:** a sample resume + JD produce a sensible match and gap report.

### Plan

- [x] Upload validation: magic bytes (PDF / DOCX), 5 MB (413), wrong type (415), image-only PDFs rejected
- [x] `services/parser.py`: pypdf / python-docx extraction, structured output schemas, delimited prompts, fake parser
- [x] `services/matcher.py`: synonyms, weighted overlap (required ×2) + embedding similarity, gaps, 3-line summary, cache per pair
- [x] Routes: `/resumes`, `/jobs`, `/matches` with pagination and owner-only 404s
- [x] Tests: magic bytes, extraction (generated PDF + DOCX), injection delimiting, scoring maths, API flows, ownership matrix rows
- [x] Verified in the container: upload PDF → job → match gives score 56, matched python/postgresql/fastapi/docker/redis, missing kubernetes/system design/aws
- [x] Docs: decision D13, `learn/phase-3.md`, `api.md`
- [ ] PR green, squash-merge, tag `v0.3.0`

### Decisions with trade-offs

- **Score formula:** pure embedding vs pure skills vs blend. Picked the brief's 70/30 blend (explainable gaps + overall fit).
- **Storage:** keep only extracted text + parsed JSON, never the file (stateless, privacy).

## Phase 2 — Knowledge base + hybrid retrieval ✅

Merged in #20, tagged `v0.2.0`. Owner chose to review the notes later (edit `server/knowledge/*` and re-run ingest).

## Phase 1 — Backend core + auth + system basics ✅

Merged in #15 and tagged `v0.1.0`. Register/login work in `/docs` locally; deploy moved to Phase 9 (D6).

## What's done

- Phases 0-2 merged (`v0.0.0` - `v0.2.0`).
- Phase 3 built and verified locally: all tests pass (97% coverage; parser 100%, matcher 99%),
  ruff + mypy clean, end-to-end upload → match checked against the running container.

## Known issues

- Ports 5432/6379 on the owner's laptop are used by another project, so GrillMe defaults to
  5433 (Postgres) and 6380 (Redis). Override with `POSTGRES_PORT` / `REDIS_PORT` in `.env`.
- On Windows, the test suite needs the compose Postgres running (`docker compose up -d db`).

## Next steps

1. Merge the Phase 3 PR on green CI, tag `v0.3.0`.
2. Phase 4 on `phase-4-interviewer`: LangGraph agent (plan → ask → evaluate → decide → finish),
   state in `interview_sessions.state`, SSE stream, answer/hint/skip/finish, evaluator with
   clamped scores, mastery updates, report, 409 on double answer, idempotent finish.

## Run locally (PowerShell)

```powershell
git checkout main
git pull
Copy-Item .env.example .env   # first time only
docker compose up --build     # API docs: http://127.0.0.1:8000/docs, Mailpit: http://127.0.0.1:8025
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
