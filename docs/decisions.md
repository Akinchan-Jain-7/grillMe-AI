# Design decisions

One section per decision: context, decision, alternatives, consequences. Newest at the bottom.

---

## D1. Postgres 17 + pgvector via the `pgvector/pgvector` image

- **Context:** we need Postgres with the `vector` extension locally and on Supabase.
- **Decision:** `pgvector/pgvector:0.8.7-pg17` in Docker Compose.
- **Alternatives:** Postgres 18 (newest major); building our own image on `postgres:17`.
- **Consequences:** local matches Supabase's Postgres major version, so SQL and index
  behaviour (HNSW, generated `tsvector`) is the same in dev and prod. The extension itself is
  enabled by an Alembic migration (`CREATE EXTENSION IF NOT EXISTS vector`), not by the image.

## D2. gitleaks as a pinned binary in CI

- **Context:** the brief requires secret scanning on every PR.
- **Decision:** download the official gitleaks release binary (pinned version) and run
  `gitleaks git` over the full history, with `.gitleaks.toml` extending the default rules.
- **Alternatives:** `gitleaks/gitleaks-action` (needs a licence key for organisation-owned
  repos, adds an indirection); the Docker image (git "dubious ownership" issues with mounted repos).
- **Consequences:** one simple shell step, same version runs locally on Windows. Only
  documented placeholders (`change-me-in-production`, `change-me-demo`) are allow-listed.

## D3. Non-default host ports for local containers

- **Context:** the owner's laptop already runs another project's Postgres on 5432 and Redis on 6379.
- **Decision:** expose GrillMe's Postgres on `127.0.0.1:5433` and Redis on `127.0.0.1:6380`,
  overridable with `POSTGRES_PORT` / `REDIS_PORT`. All ports bind to `127.0.0.1` only.
- **Alternatives:** keep the defaults and make everyone stop other stacks; no host ports at all
  (but then tools on the host can't reach the DB).
- **Consequences:** `DATABASE_URL` in `.env.example` uses port 5433. Inside Docker the
  containers still talk on their normal ports.

## D4. Compose grows with the code

- **Context:** the final compose file has `db`, `mailpit`, `server`, `client` and `redis` (profile).
- **Decision:** Phase 0 ships only the infrastructure services. `server` is added in Phase 1,
  `client` in Phase 5.
- **Alternatives:** placeholder server/client containers from day one.
- **Consequences:** `docker compose up` always starts things that really exist and work.

## D5. Default OpenAI model names (to re-check before Phase 8)

- **Context:** model names and prices change often. They are configuration, not code.
- **Decision:** `.env.example` defaults to `gpt-5-mini` (chat + eval),
  `text-embedding-3-small` (1536-dim, matches `vector(1536)`), `gpt-4o-mini-transcribe` (speech).
  Prices are only used to log estimated cost and live in env vars.
- **Alternatives:** larger models for evaluation (better scoring, higher cost).
- **Consequences:** before the real-provider eval runs in Phase 8 we re-check the current
  model list and prices on openai.com and update `.env.example` + this entry. (Phase 1 note:
  the installed `openai` SDK already lists newer families such as `gpt-5.4-mini`; switching is
  a one-line env change once their prices are confirmed.)

## D6. Deploy once, in Phase 9 (owner's decision)

- **Context:** the brief planned an early API + DB deploy at the end of Phase 1 and a live MVP
  deploy in Phase 5, to surface hosting problems early.
- **Decision:** the owner chose to build and verify everything locally with Docker Compose and
  deploy only in Phase 9. Phase 1 is "done" when register/login work in `/docs` locally;
  Phase 5 is "done" when the full journey works on the local stack.
- **Alternatives:** early deploys as in the brief (earlier feedback on cold starts, Supabase
  pooling, CORS), at the cost of creating accounts now.
- **Consequences:** hosting-specific issues (Supabase session pooler, Render cold starts,
  Vercel rewrites) are found in Phase 9. To reduce that risk, the server already runs as the
  same Docker image locally that Render will run, disables prepared statements for PgBouncer,
  and reads every host-specific value from env vars.

## D7. Rate limiting with `limits` (the engine under slowapi) via FastAPI dependencies

- **Context:** the brief names slowapi. Its decorator API keys limits by request only and
  needs a `request` argument on every route; we also need limits **per email** (from the JSON
  body) and **per user id** (from the access token).
- **Decision:** use `limits` directly (the library slowapi is built on) inside small FastAPI
  dependencies: `limit_by_ip`, `limit_by_user`, and `enforce_rate_limit(limit, key)` for
  custom keys such as the login email. Storage is Redis when `REDIS_URL` is set, else memory.
  Over the limit → 429 with `Retry-After`. If the storage is down, requests are allowed
  (fail open) and a warning is logged.
- **Alternatives:** slowapi decorators (no per-email key without reading the body twice);
  a hand-written Redis counter (re-implements fixed windows and storage backends).
- **Consequences:** one dependency fewer, the same algorithms and storage options as slowapi,
  and every limit is visible in the route signature.

## D8. Small additions to the brief's data model

- `users.is_demo`: the demo account must be read-only (no password change, no delete) and has
  its own daily session limit; a flag is simpler than a special email check.
- `knowledge_chunks.content_hash` / `questions.content_hash` (unique): ingest upserts by
  content hash so re-running it only embeds changed chunks (brief §8.3).
- `tsv` on `questions` too, so the question bank gets the same hybrid search as notes.
- `usage_logs.user_id` is `ON DELETE SET NULL` (not CASCADE): cost statistics stay correct
  after a user deletes their account, while the row no longer identifies anyone (it never
  contains user text).
- Interview sessions keep `resume_id` / `jd_id` with `ON DELETE SET NULL`, so deleting a resume
  doesn't erase interview history.

## D9. Windows development notes

- psycopg's async mode can't run on Windows' default Proactor event loop. Alembic's `env.py`
  and the test suite use a Selector loop on Windows. Inside Docker (Linux) nothing changes.
- Coverage is configured with `concurrency = ["greenlet", "thread"]` because SQLAlchemy async
  runs DB calls in greenlets; without it, lines after `await` look uncovered.
