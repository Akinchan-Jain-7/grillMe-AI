# Progress

Source of truth for where the build is. Updated at the end of every session.

## Phase table

| Phase | Name | Branch | Status |
|---|---|---|---|
| 0 | Foundation | `phase-0-foundation` | ✅ merged (#14), `v0.0.0` |
| 1 | Backend core + auth + system basics | `phase-1-backend-core` | ✅ merged (#15), `v0.1.0` |
| 2 | Knowledge base + hybrid retrieval | `phase-2-retrieval` | 🟡 PR open, awaiting owner's notes review |
| 3 | Resume/JD parsing + match | `phase-3-parsing-match` | ⚪ not started |
| 4 | Interviewer agent + evaluator | `phase-4-interviewer` | ⚪ not started |
| 5 | Frontend core + MVP (local) | `phase-5-frontend-mvp` | ⚪ not started |
| 6 | Voice, practice, dashboard, settings, admin | `phase-6-features` | ⚪ not started |
| 7 | Hardening + e2e | `phase-7-hardening` | ⚪ not started |
| 8 | Evaluation | `phase-8-evaluation` | ⚪ not started |
| 9 | Production deployment + polish | `phase-9-production` | ⚪ not started |

**Plan change (D6):** the owner decided to deploy only in Phase 9. Phases 1 and 5 are "done"
when they work on the local Docker Compose stack.

## Phase 2 — Knowledge base + hybrid retrieval

**Done when:** retrieval tests pass and ingest runs. Then the owner reviews the notes (hard stop).

### Plan

- [x] Notes for 10 topics in `server/knowledge/notes/` (74 sections/chunks)
- [x] `questions.json` (82 questions: topic, difficulty, role tags, key points) and `presets.json` (5 presets)
- [x] Migration: stable `ref` on `knowledge_chunks` and `questions` (D11)
- [x] `scripts/ingest.py`: chunk by heading, embed in batches, upsert by ref + content hash, bump `kb_version`
- [x] `services/retriever.py`: vector + FTS top-20, RRF (k=60), MMR (λ=0.7), filters, 7-day exclusion, cache
- [x] `eval/retrieval_set.json` draft (50 queries)
- [x] Tests: chunking, incremental ingest, RRF/MMR maths, known rankings per mode, filters, cache + version invalidation, exclusion after cache, eval-set refs valid
- [x] Docs: decisions D10-D12, `learn/phase-2.md`
- [ ] PR green, squash-merge, tag `v0.2.0`
- [ ] **Owner reviews the knowledge notes** (hard stop)

### Decisions with trade-offs

- **Chunking:** fixed token windows vs one chunk per heading. Picked headings (precise citations; D10).
- **Fusion:** weighted score sum vs RRF. Picked RRF (no score normalisation needed).
- **Caching point:** cache the final ranked list per kb_version, apply per-user exclusion after (D12).

## Phase 1 — Backend core + auth + system basics ✅

Merged in #15 and tagged `v0.1.0`. Register/login work in `/docs` locally; deploy moved to Phase 9 (D6).

## What's done

- Phases 0 and 1 merged (`v0.0.0`, `v0.1.0`).
- Phase 2 built and verified locally: full test suite passes (96% coverage), ruff + mypy clean,
  `uv run python -m scripts.ingest` loads 74 chunks + 82 questions; a second run embeds 0.

## Known issues

- Ports 5432/6379 on the owner's laptop are used by another project, so GrillMe defaults to
  5433 (Postgres) and 6380 (Redis). Override with `POSTGRES_PORT` / `REDIS_PORT` in `.env`.
- On Windows, the test suite needs the compose Postgres running (`docker compose up -d db`).

## Next steps

1. Owner reviews `server/knowledge/notes/*.md`, `questions.json` and `presets.json`
   (accuracy, tone, missing topics). Edits are welcome directly in the files.
2. Merge the Phase 2 PR on green CI, tag `v0.2.0`.
3. Phase 3 on `phase-3-parsing-match`: upload validation (magic bytes, 5 MB), `parser.py`
   (pypdf / python-docx → structured resume/JD via JSON schema), `matcher.py`, resumes/jobs/
   matches routes, tests.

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
