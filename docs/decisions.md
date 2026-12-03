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

## D10. Knowledge chunks follow the notes' sections (smaller than 300-500 tokens)

- **Context:** the brief suggests chunks of about 300-500 tokens. Our notes are written with
  one focused idea per `## ` section, and those sections come out at roughly 90-250 tokens.
- **Decision:** one chunk per section, split further only above 500 tokens. Small sections are
  not merged with their neighbours.
- **Alternatives:** merge neighbouring sections up to ~400 tokens (fewer, broader chunks).
- **Consequences:** each citation points at one precise section, and the ideal-answer outline
  can cite exactly what it used. Phase 8 eval measures Recall@5 / MRR; if merged chunks score
  better, we change `MAX_CHUNK_TOKENS` / merging and re-ingest (one command).

## D11. Stable `ref` ids for knowledge rows

- **Context:** UUIDs change whenever rows are recreated, but citations, the eval set and the
  "already asked" filter need ids that survive re-ingest.
- **Decision:** every chunk has `ref = "<topic>/<heading-slug>"` and every question has a
  hand-written `ref` (`"dbms-004"`), both unique. Ingest upserts by `ref` and compares a
  content hash, so unchanged rows are never re-embedded.
- **Consequences:** `content_hash` is no longer unique (the `ref` is the key). Renaming a
  heading creates a new chunk and deletes the old one, which is the right behaviour.

## D12. Retrieval details

- **Full-text query uses OR, not AND:** `plainto_tsquery` ANDs every word, so a full natural
  question almost never matches. We OR the stemmed terms and rank with `ts_rank_cd`.
- **What is cached:** the final ranked list (up to 20 hits, after RRF and MMR) per
  `kb_version + kind + mode + query + filters`, for 1 hour. The per-user "asked in the last
  7 days" filter is applied after reading the cache, so cached entries never contain or depend
  on one user's history (brief §8.4).
- **MMR orders the whole candidate list** (not only the top k), so removing excluded items from
  a cached list still leaves a sensibly diverse order.
- **Fake embeddings ignore stopwords**, otherwise words like "what" and "is" dominate the
  bag-of-words vectors and local demos retrieve unrelated sections. Real embeddings are used
  for every measured number.
- **Eval-driven:** `mode` (`vector`, `fts`, `hybrid`, `hybrid_mmr`) exists so Phase 8 can
  measure each stage; a stage is kept only if it helps.

## D13. Parsing and matching details

- **Wrong file type is 415, too big is 413:** the type check uses magic bytes (`%PDF-`, or a
  ZIP containing `word/document.xml` for DOCX), never the file name or Content-Type header.
  Scanned (image-only) PDFs are rejected with a clear message; OCR is out of scope.
- **Skills are normalised twice:** the LLM output is passed through `normalise_all`
  (lower-case + synonyms + de-dupe), so "K8s", "Kubernetes" and "kubernetes" all match.
- **Fake parser:** with `LLM_PROVIDER=fake`, a keyword parser (known-skills vocabulary,
  "Projects:" / "Experience:" bullet sections, "Nice to have" split for JDs) replaces the LLM.
  It is only for tests and offline demos; real parsing quality is measured with the real model.
- **Match cache holds the whole result:** `match:<resume_id>:<jd_id>` stores the serialized
  match (no TTL). A pair can only belong to one user (ownership is checked before the lookup),
  so the entry never mixes users. Deleting a resume or JD deletes its cache entries first.
- **Admins see only their own documents:** the roles table gives admins usage stats and
  re-ingest, not access to other users' resumes, so admin requests for another user's
  resume get 404 like everyone else.

## D14. Interviewer agent design

- **State lives in the database, not in LangGraph's checkpointer:** each request loads
  `interview_sessions.state` (JSON), runs the graph until it needs the user, and saves the new
  state in the same transaction. One table, easy to inspect, and any API instance can continue
  any interview (stateless API).
- **Streaming happens outside the graph:** `prepare_question` only builds the prompt. The SSE
  endpoint streams the model's tokens and then `record_question` saves the turn. Graph nodes stay
  short and testable, and a client that refreshes mid-stream gets the saved question re-sent.
- **Follow-up rule:** overall score below 6/10 and fewer than 2 follow-ups on this item, and not
  skipped. Kept as a pure `decide()` function with a test table.
- **Concurrency:** answer, skip, hint and finish lock the session row (`SELECT ... FOR UPDATE`)
  and check the phase; a second answer to the same question gets 409. Finish is idempotent.
- **Hints cost no AI call:** the hint is the first key point of the bank question (or a generic
  structure tip for project questions), and costs 1 point on that answer.
- **Daily limit counts from midnight IST** (`MAX_SESSIONS_PER_DAY`, `DEMO_MAX_SESSIONS_PER_DAY`);
  over the limit is 429 with `Retry-After` until the next midnight.
- **Scoring rules stay in code:** the model proposes four 1-10 criteria; clamping, weights,
  hint penalty and skip = 0 are applied by `evaluator.py`, so a prompt injection can't change them.
- **LangGraph version:** 1.2 with the `Runtime` context API (DB session, user id, session id are
  passed as context, never stored in the state).

## D15. Scalability notes (what breaks at 10x / 100x users)

Documented, not built (brief §4):

- **Several API instances:** already stateless (interview state in Postgres). Set `REDIS_URL`
  so rate limits and caches are shared; without it each instance counts separately.
- **Database connections:** each instance opens a pool of up to 10 connections. At 10x, put
  PgBouncer / the Supabase pooler in transaction mode (prepared statements are already off).
- **LLM latency and cost dominate:** cache plans, retrieval results and embeddings (done);
  set per-user daily limits (done) and per-plan quotas; stream tokens so users see progress.
- **Voice transcription:** move to a worker queue (e.g. Redis + a worker process) so a slow
  transcription doesn't hold a web worker; the API returns a job id and streams the result.
- **Read-heavy dashboards:** add a read replica and point dashboard/report queries at it;
  precompute daily aggregates.
- **Vector search:** HNSW in pgvector is fine to millions of rows; beyond that, tune `ef_search`,
  partition by topic, or move vectors to a dedicated store.
- **Hot interview rows:** one row lock per session is per user, so it doesn't contend across users.

## D16. Where the web app keeps tokens

- **Context:** the SPA and the API live on different origins (Vercel and Render), so a
  first-party httpOnly cookie isn't available without a shared custom domain.
- **Decision:** the access token (15 min) lives only in memory. The refresh token (7 days) lives
  in `localStorage` and is rotated on every refresh; reusing an old one revokes every session
  (server-side reuse detection). On a 401 the client refreshes once and retries, else logs out.
- **Trade-off:** any script running on the page (XSS) could read the refresh token. Mitigations:
  strict Content-Security-Policy (`script-src 'self'`), React escaping, no
  `dangerouslySetInnerHTML` (an ESLint rule bans it), markdown rendered without raw HTML, and
  rotation + reuse detection limits how long a stolen token is useful.
- **Alternative for later:** serve app and API under one custom domain (`app.` and `api.`) and
  move the refresh token into an `httpOnly; Secure; SameSite=Strict` cookie scoped to
  `/api/v1/auth`. Scripts can't read it; CSRF risk stays low because only the refresh endpoint
  reads the cookie and it returns tokens rather than performing actions.

## D17. Frontend tooling choices

- **TypeScript 5.9, not 7:** `create-vite` now installs TypeScript 7 (the native port), but
  `typescript-eslint` (type-aware linting, required by the brief) supports TypeScript < 6.1 and
  `openapi-typescript` declares `^5`. We pin `~5.9`; revisit when the linters support 7.
- **ESLint instead of oxlint:** the Vite template switched to oxlint; the brief asks for
  type-aware ESLint, which also lets us ban `dangerouslySetInnerHTML` with a rule.
- **shadcn-style components written by hand:** a handful of small components on top of Radix
  primitives (`components/ui/`), instead of running the shadcn CLI, so every file is short and
  explainable.
- **`GET /interviews/presets`:** added so the setup screen reads presets from the server
  (single source: `knowledge/presets.json`) instead of duplicating them in the client.
- **Client container:** static build served by unprivileged nginx (port 8080) with SPA fallback,
  long-lived caching for hashed assets, and the security headers + CSP. nginx doesn't merge
  `add_header` across levels, so cache rules use `expires` to keep the headers.
- **Fresh tokens before first render:** after a reload, `main.tsx` refreshes the access token
  once before rendering, so the first screen doesn't fire a burst of 401s.

## D18. Phase 6 additions

- **`practice_attempts` table (new):** the brief's data model has no place for practice
  answers, but they are needed to show today's results, to update mastery and to exclude
  practised questions for 7 days (brief §8.4 "sessions or practice"). One small table, keyed by
  user and question, cascades on user delete. This is an addition, not a rewrite of the model.
- **Daily set survives a cache loss:** questions already answered today are put back first when
  the set has to be rebuilt (e.g. the in-memory cache was cleared by a restart).
- **`POST /auth/demo` (new):** "Try demo" logs into the shared demo account without a password,
  so no credential ships in the web app. It is rate-limited per IP; the demo account can't change
  its profile/password or delete itself, and has its own daily interview limit.
- **Voice answers:** the 2-minute limit is enforced by the browser recorder; the server enforces
  the 10 MB cap and checks the container by magic bytes (WebM, Ogg, WAV, MP4/M4A, MP3). Measuring
  duration server-side would need an audio decoder (ffmpeg) in the image; the size cap is the
  practical guard. Audio is transcribed in memory and never stored.
- **Admin routes answer 403 (not 404) to non-admins:** the routes themselves aren't secret; the
  web app simply hides the Admin link and shows its normal 404 page.
- **Seed account emails use `grillme-ai.dev`:** special-use domains such as `.local` fail email
  validation, so accounts created with them could never log in (found in the browser check,
  covered by a regression test).
- **Seeding costs nothing:** `seed_demo.py` writes realistic sessions, scores and mastery
  directly instead of running interviews through the AI provider.

## D19. End-to-end testing and hardening choices

- **Playwright against the real Docker stack** (fake AI provider) rather than a mocked API:
  catches integration bugs between nginx, the SPA, the API and Postgres at zero AI cost.
- **Five journeys, not fifty:** the three brief journeys plus accessibility (axe, WCAG A/AA,
  serious/critical only) and responsive overflow checks at 375/768/1280 px.
- **Colour tokens changed for contrast:** light-mode accent orange-600 → orange-700 and darker
  success/warning/danger text, so text meets WCAG AA (found by axe).
- **Coverage gate:** server ≥ 90% overall (and ≥ 80% on `services/`, as the brief asks). No
  client coverage gate yet: the client's critical paths are covered by e2e instead.
- **Rate limits in e2e:** each run registers two users, within the 5/hour register limit. Local
  reruns within an hour may hit it; `docker compose restart server` resets the in-memory counters.

## D20. How the evaluation works (and what isn't measured yet)

- **One script, five sections** (`eval/run_eval.py`): retrieval (Recall@5, MRR per mode on 50
  labelled queries), repeat rate (5 simulated sessions, with/without the 7-day filter), scoring
  reliability (Spearman + MAE vs human labels, std dev over 3 runs), performance (avg/p95 latency,
  tokens and cost per interview from `usage_logs`) and caching (same interview cold vs warm).
- **Fake runs never count:** with `LLM_PROVIDER=fake` results go to `eval/results/fake/`
  (git-ignored) and the script prints a warning. Only `LLM_PROVIDER=openai` results in
  `eval/results/` are quoted in the README.
- **Recall@5 definition:** share of a query's relevant refs found in the top 5, averaged over
  queries; MRR uses the rank of the first relevant ref (top 20 searched).
- **Scoring labels come from the owner:** 30 answers (3 per question, strong / partial / weak,
  including one prompt-injection attempt) in `eval/answers_labeled.json`; the section is skipped
  until at least 10 are labelled.
- **No metrics in the README until the real runs:** every results cell stays
  `TBD (measured in Phase 8)` until then (brief rule 3).

## D21. Pre-deployment polish (stretch goals)

- **Shareable report links:** a signed JWT (`type: "share"`, 7-day expiry) in the URL path,
  verified by the public `GET /interviews/shared/{token}`. Stateless: nothing to store; deleting
  the interview or the account kills every link. Invalid, expired and deleted all return the same
  404. The shared view contains the report (answers included, which the share button warns about)
  but no account details.
- **Theme toggle:** system / light / dark, stored in `localStorage`, applied before the first
  paint. The preference logic lives in a new `client/src/lib/theme.ts` so the UI component file
  only exports components (React fast-refresh rule).
- **Not done (still stretch):** Prometheus `/metrics` and a reranker experiment; the per-topic
  progress chart is covered by the dashboard's mastery chart.
- **README restructured recruiter-first**; results and the live link stay `TBD` until Phase 8
  runs and the Phase 9 deploy.

## D22. What the Phase 8 numbers changed

- **Question-bank retrieval switched to vector-only** (`retriever.QUESTION_MODE`): it scored
  Recall@5 0.94 / MRR 0.90 vs 0.82 / 0.73 for hybrid + MMR. Questions are one sentence, so
  full-text search adds noise (0.62 / 0.53 alone). Notes keep hybrid + MMR (1.00 / 0.927, best).
- **Reasoning effort setting (`OPENAI_REASONING_EFFORT`, default `low`) and a 60 s timeout:**
  the first real run failed because `gpt-5-mini` scoring calls took ~24 s with default reasoning
  against a 30 s timeout. `minimal` was faster in a quick probe (~13 s vs ~20 s) but scored the
  same answer noticeably higher; `low` was kept for scoring quality. Answer evaluation is still
  slow (avg 28 s, p95 59 s): the main open performance item.
- **Embedding model in the content hash:** switching from the fake to the real embedding model
  didn't re-embed unchanged chunks, which would have mixed vectors from two models in one index.
  The model name is now part of the hash (regression test added).
- **Reference labels are AI-written:** the owner chose not to label; the scores in
  `eval/answers_labeled.json` were written by the AI assistant before seeing evaluator output and
  the README says so. Spearman 0.92 / MAE 0.79 is agreement with that reference, not with humans.
- **Caching:** embeddings and retrieval are cached well (embedding calls halved warm), but
  end-to-end latency didn't change because the chat model dominates; the cache's value is cost
  and provider load rather than speed.
- **Eval isolation:** real runs use a separate `grillme_eval` database so dev data isn't touched.

## D23. Live voice interview (requested by the owner)

- **Context:** the owner wants a real interview feel: an AI interviewer that talks. A full answer
  evaluation averages 28 s (D22), so scoring between turns would mean half a minute of silence.
- **Decision:** a separate live mode. After each answer one quick structured call (`react`,
  reasoning effort `minimal`) returns a short spoken reaction, whether the answer was shallow, and a
  follow-up. Planned questions are asked as written in the question bank, with no model call. All
  answers are scored concurrently in `POST /finish` with the unchanged evaluator, so live and text
  scores mean the same thing. Text mode is unchanged.
- **Voice:** `gpt-realtime-2.1-mini` through a short server-side Realtime session, told to read the
  line word for word. OpenAI shuts down every `/audio/speech` model on 2027-01-06 and names this as
  the replacement. Speech-to-text moved to `gpt-transcribe` for the same reason (old models stop on
  2027-02-26).
- **Streaming the voice:** waiting for the whole clip took 5.2-8.6 s in the first real test. Raw PCM
  is now streamed and played as it arrives; the first audio came after 1.9-2.4 s (3 lines). In a full
  real interview the reply started 5.3-6.6 s after the answer was sent (6 turns): about 1.2 s
  transcription, 2.5 s reaction, 2 s voice.
- **Alternative, full speech-to-speech in the browser (Realtime over WebRTC):** lower delay and
  interruptions, but the model would run the interview itself. We'd lose the question plan, the
  grounding and the testable agent, and it has no free fallback.
- **Fallback:** with the fake provider, or if the AI voice fails, the browser's `speechSynthesis`
  speaks. The room says so, because the fake provider doesn't understand speech.
- **Turn-taking:** the browser ends an answer after 3 s of silence (people pause to think), at
  2 minutes, or on "I'm done". The threshold is a fixed loudness; noisy rooms need the button.
- **Safety:** `/speech` only reads text from our own state, never from the request, so nobody can
  use the paid voice for arbitrary text. The microphone records only while it is the user's turn.
- **Trade-offs:** live questions aren't reworded per role; no hints in live mode; the closing wait
  is about as long as the slowest single evaluation.

## D24. Production setup

- **Context:** first deployment, free tiers only (Vercel, Render, Supabase).
- **Decision:** API and database both in Singapore. Render has no India region, and a request makes
  several queries but crosses the user-to-API distance once, so the database belongs next to the API.
- **Supabase Data API off:** it would expose the `public` tables over HTTP, and we don't use it.
  Authorization lives in our API (ownership filter on every query), not in row-level security.
- **No SMTP and no Redis yet:** password-reset emails don't arrive, and cache and rate limits live in
  the memory of the single instance, so they reset when it sleeps or redeploys.
- **Known deadline:** OpenAI shuts down `gpt-5-mini` on 2026-12-11. The model names are env vars, so
  the switch is a change on Render (`OPENAI_CHAT_MODEL`, `OPENAI_EVAL_MODEL`, `PRICE_*`), but the
  evaluation should be re-run because the README numbers belong to `gpt-5-mini`.
- **Alternatives:** Mumbai database (slower per query), paid always-on instance (no cold start, costs
  money).

## D25. The shared demo account can't take uploads

- **Context:** everyone who clicks "Try the demo" uses the same account. A real resume was uploaded
  there, where every other visitor could read it.
- **Decision:** `not_demo` in `deps.py` answers 403 when the demo account adds or deletes a resume or a
  job, and the setup page hides the upload form and says the demo is shared. Deleting is blocked too, so
  one visitor can't remove the sample data for everyone.
- **Still shared:** answers given in demo interviews. `scripts/seed_demo.py` resets the account.
- **Alternative:** a private copy of the demo per visitor. Cleaner, but it needs cleanup of old copies
  and makes the daily interview limit (which protects the AI budget) easy to get around.
