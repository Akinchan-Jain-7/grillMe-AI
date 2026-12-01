# Progress

Source of truth for where the build is. Updated at the end of every session.

## Phase table

| Phase | Name | Branch | Status |
|---|---|---|---|
| 0 | Foundation | `phase-0-foundation` | 🟡 in progress |
| 1 | Backend core + auth + system basics | `phase-1-backend-core` | ⚪ not started |
| 2 | Knowledge base + hybrid retrieval | `phase-2-retrieval` | ⚪ not started |
| 3 | Resume/JD parsing + match | `phase-3-parsing-match` | ⚪ not started |
| 4 | Interviewer agent + evaluator | `phase-4-interviewer` | ⚪ not started |
| 5 | Frontend core + MVP deploy | `phase-5-frontend-mvp` | ⚪ not started |
| 6 | Voice, practice, dashboard, settings, admin | `phase-6-features` | ⚪ not started |
| 7 | Hardening + e2e | `phase-7-hardening` | ⚪ not started |
| 8 | Evaluation | `phase-8-evaluation` | ⚪ not started |
| 9 | Production deployment + polish | `phase-9-production` | ⚪ not started |

## Phase 0 — Foundation

**Done when:** `docker compose up` starts cleanly and CI is green.

### Plan

- [x] Clone repo, save brief as `CLAUDE.md` on `main`
- [x] `.gitattributes` (LF everywhere), `.editorconfig`, `.gitignore`, `LICENSE` (MIT)
- [x] `.env.example` with every variable from the brief (§14), documented, safe defaults
- [x] `docker-compose.yml`: Postgres 17 + pgvector 0.8.7, Mailpit, Redis under the `redis` profile
- [x] `.gitleaks.toml` + CI job that scans full history
- [x] CI skeleton (`.github/workflows/ci.yml`): gitleaks + compose health check
- [x] PR template
- [x] README skeleton, `docs/PROGRESS.md`, first `docs/decisions.md` entries, `docs/learn/phase-0.md`
- [x] Verified locally: `docker compose --profile redis up --wait` → all healthy, `CREATE EXTENSION vector` works
- [ ] GitHub hygiene: description, topics, milestones per phase, issues (needs `gh auth login`)
- [ ] Open PR, CI green, squash-merge, tag `v0.0.0`

### Decisions with trade-offs

- **Postgres version:** 17 (matches Supabase's current default) vs 18 (newest). Picked 17 so local = prod.
- **Gitleaks in CI:** official binary from GitHub releases vs `gitleaks-action` vs Docker image.
  Picked the binary: no licence key, no container permission quirks, pinned version.
- **Compose scope in Phase 0:** infra only (db, mailpit, redis). The `server` and `client`
  services are added in the phases that create them, so `docker compose up` never points at
  code that doesn't exist yet.

## What's done

- Phase 0 files written and the stack verified locally (see plan).

## Known issues

- `gh` CLI is installed but not logged in, so PRs/milestones/issues/merge wait on the owner
  running `gh auth login`.
- Ports 5432/6379 on the owner's laptop are used by another project, so GrillMe defaults to
  5433 (Postgres) and 6380 (Redis). Override with `POSTGRES_PORT` / `REDIS_PORT` in `.env`.

## Next steps

1. Owner runs `gh auth login`.
2. Set repo description/topics, create milestones + Phase 0/1 issues, open the Phase 0 PR.
3. Merge on green CI, tag `v0.0.0`, start Phase 1 on `phase-1-backend-core`.

## Run locally (PowerShell)

```powershell
git checkout main
git pull
Copy-Item .env.example .env   # first time only
docker compose up             # add --profile redis for Redis
```
