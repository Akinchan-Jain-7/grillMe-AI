# Phase 0 — Foundation (study guide)

## What we built and why

Before writing any app code we set up the things every later phase relies on:

- **A reproducible local stack** (`docker-compose.yml`): Postgres with pgvector, Mailpit (a
  fake SMTP server with a web inbox) and optional Redis. Anyone can run `docker compose up`
  and get the same databases, on any OS.
- **Configuration by environment variables** (`.env.example`): the app never hard-codes
  secrets or URLs. The example file documents every variable with a safe default.
- **Guard rails in CI** (`.github/workflows/ci.yml`): gitleaks scans the whole git history for
  secrets, and a job proves the compose stack becomes healthy. Later phases add lint, types,
  tests, builds and e2e to the same file.
- **Repo hygiene:** `.gitattributes` forces LF line endings (Windows + Linux stay identical),
  `.editorconfig` keeps formatting consistent across editors, MIT licence, PR template.

## Key concepts in simple words

- **Container healthcheck:** a command Docker runs repeatedly (e.g. `pg_isready`) to decide if
  a service is actually ready, not just started. `docker compose up --wait` blocks until all
  healthchecks pass, which is what CI uses.
- **Compose profiles:** services tagged with a profile (Redis here) only start when you ask
  for that profile. Optional infrastructure stays optional.
- **Binding to 127.0.0.1:** ports are reachable from your laptop but not from other machines
  on the network. Safer default for dev databases.
- **Secret scanning:** regex + entropy rules over every commit. History matters: deleting a
  secret in a later commit does not remove it from git.
- **12-factor config:** the same code runs in dev, CI and prod; only env vars change.

## Files to read, in order

1. `docker-compose.yml`
2. `.env.example`
3. `.github/workflows/ci.yml` and `.gitleaks.toml`
4. `.gitattributes`, `.editorconfig`, `.gitignore`
5. `docs/decisions.md` (D1–D5)

## Rejected alternatives

- Installing Postgres directly on Windows: version drift between machines, harder to reset.
- gitleaks GitHub Action: licence key needed for org repos, less transparent than one command.
- Placeholder API/web containers in Phase 0: they would "start" without proving anything.

## Interview questions

1. **Why Docker Compose for local dev?** Same versions for everyone, one command to start,
   easy to wipe (`docker compose down -v`), mirrors how services talk in production.
2. **What is the difference between a container starting and being healthy?** Started = the
   process launched. Healthy = its healthcheck passes (e.g. Postgres accepts connections).
3. **Why commit `.env.example` but not `.env`?** The example documents config with safe
   values; `.env` holds real secrets for one machine and must never reach git.
4. **How do you stop secrets leaking into a repo?** `.gitignore` for env files, secret
   scanning in CI (gitleaks), secrets only in host dashboards / CI secrets, rotate anything leaked.
5. **Why scan full git history, not just the latest commit?** A secret removed later is still
   in history and in every clone.
6. **Why `.gitattributes` with `eol=lf`?** Windows git can convert to CRLF, which breaks shell
   scripts in Linux containers and creates noisy diffs.
7. **What is pgvector?** A Postgres extension that adds a `vector` column type and
   nearest-neighbour search (cosine/L2) with indexes like HNSW, so embeddings live next to
   relational data.
8. **Why make Redis optional?** For a single instance, in-memory cache and rate limits are
   enough. Redis becomes required only when several API instances must share state.
9. **Why bind dev ports to 127.0.0.1?** Not exposed to the local network; a dev DB with a weak
   password shouldn't be reachable by others.

## Exercise

Change `POSTGRES_PORT` in your `.env` to `5544`, run `docker compose up -d --wait`, and
connect with `docker compose exec db psql -U grillme -d grillme`. Then run
`CREATE EXTENSION IF NOT EXISTS vector; SELECT '[1,2,3]'::vector <=> '[1,2,4]'::vector;`
and explain what the number means (cosine distance).
