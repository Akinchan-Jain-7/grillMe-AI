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
  model list and prices on openai.com and update `.env.example` + this entry.
