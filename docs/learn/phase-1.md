# Phase 1 — Backend core, auth and system basics (study guide)

## What we built and why

The API skeleton that every feature sits on:

- **Config** (`config.py`): every setting comes from env vars, validated by pydantic-settings.
  In prod the app refuses to start with the placeholder JWT secret.
- **Database** (`db.py`, `models.py`, `alembic/`): async SQLAlchemy 2 with psycopg 3, all 12
  tables from the brief in one migration, with CHECK / UNIQUE / FK constraints, HNSW vector
  indexes and GIN full-text indexes.
- **Auth** (`security.py`, `routes/auth.py`): argon2id passwords, short-lived access JWTs,
  long-lived refresh JWTs that work exactly once, reuse detection, password reset by email.
- **Authorization** (`deps.py`): `current_user` reloads the user from the DB on every request;
  `require_admin`; an ownership test matrix that fails if a new route isn't classified.
- **Rate limiting** (`deps.py`): per IP, per email and per user, 429 + `Retry-After`.
- **Middleware** (`middleware.py`): request id, JSON logs, security headers, body size limit.
- **Provider interface** (`services/llm.py`, `speech.py`): one place for all AI calls, with a
  free deterministic `fake` provider, retries with backoff + jitter, and usage/cost logging.
- **Cache** (`services/cache.py`): Redis or in-memory behind the same 3 functions; fail open.
- **Docker**: multi-stage, non-root API image that migrates then serves; added to compose.

## Key concepts in simple words

- **Access vs refresh token:** the access token is a 15-minute pass sent on every request; it
  is never stored server-side (fast to check). The refresh token lasts 7 days, is only sent to
  `/auth/refresh`, and its id (`jti`) *is* stored, so the server can revoke it.
- **Refresh rotation:** each refresh returns a *new* refresh token and revokes the old one. If
  an old (revoked) token shows up again, someone copied it, so we revoke every session.
- **Algorithm pinning:** `jwt.decode(..., algorithms=["HS256"])`. Without it, an attacker
  could send a token with `alg: none` (no signature) and some libraries would accept it.
- **argon2id:** a password hash designed to be slow and memory-hard, so stolen hashes are
  expensive to brute-force. Each hash has its own random salt.
- **Timing-safe login:** for an unknown email we still verify against a dummy hash, so the
  response time doesn't reveal which emails have accounts. Same error message for all failures.
- **Why reload the user every request:** a deactivated or deleted user is locked out
  immediately instead of keeping access until the token expires.
- **404 vs 403 for other users' data:** returning 404 doesn't even confirm the item exists.
- **Fixed-window rate limit:** count hits per key per window ("5/minute"); over the limit,
  return 429 and tell the client when to retry.
- **Exponential backoff with jitter:** wait `random(0, 0.5 * 2^attempt)` seconds between
  retries. Exponential so we back off a struggling service; random so many clients don't all
  retry at the same instant (thundering herd).
- **Fail open (cache):** if Redis is down, treat it as a cache miss and keep serving. A cache
  is an optimisation, never a dependency.
- **Liveness vs readiness:** `/health` says the process is alive (restart it if not);
  `/ready` says its dependencies work (stop sending traffic if not).
- **Pure ASGI middleware:** wraps `send`/`receive` directly instead of buffering the whole
  response, so streaming (SSE in Phase 4) keeps working.

## Files to read, in order

1. `server/app/config.py`
2. `server/app/db.py`, then `server/app/models.py`
3. `server/alembic/versions/*_initial_schema.py`
4. `server/app/security.py`
5. `server/app/deps.py`
6. `server/app/routes/auth.py`, `routes/users.py`, `routes/system.py`
7. `server/app/middleware.py`, then `server/app/main.py`
8. `server/app/services/llm.py`, `cache.py`, `speech.py`, `mail.py`
9. `server/tests/conftest.py`, then `test_auth.py` and `test_ownership.py`
10. `server/Dockerfile`, `docker-compose.yml`, `.github/workflows/ci.yml`

## Rejected alternatives

- **Sessions in cookies + server-side session store:** simpler revocation, but the brief wants
  a stateless API for horizontal scaling; JWT access + DB-tracked refresh gives both.
- **bcrypt:** fine, but argon2id is the current OWASP first choice and memory-hard.
- **slowapi decorators:** can't key by email from the JSON body cleanly (decision D7).
- **SDK built-in retries:** they work, but our own loop makes every attempt visible in logs
  and testable without network.
- **Rolling back a test transaction per test:** faster, but app code calls `commit()`;
  truncating tables after each test is simpler to reason about.

## Interview questions

1. **How does your refresh token rotation work, and what is reuse detection?** Each refresh
   token id is stored; using it revokes it and issues a new pair. A revoked token used again
   means theft or replay, so all the user's refresh tokens are revoked.
2. **Why are access tokens short-lived and not stored?** Checking them needs no DB lookup of
   the token; the short lifetime limits damage if one leaks. Revocation happens at refresh.
3. **How do you avoid user enumeration?** Same 401 message for every login failure, dummy hash
   for unknown emails (timing), forgot-password always returns 202.
4. **What does `FOR UPDATE` do in `rotate_refresh_token`?** Locks the token row so two
   concurrent refreshes with the same token can't both succeed.
5. **Why store only a SHA-256 of the reset token?** If the DB leaks, the hashes can't be used
   as reset links. (SHA-256 is fine here because the token is 256 random bits, unlike passwords.)
6. **How would you scale rate limiting to 3 API instances?** Point `REDIS_URL` at a shared
   Redis; counters are then global instead of per process.
7. **What happens if OpenAI is down?** Up to 3 retries with jittered backoff, then `LLMError`,
   which the app turns into a friendly 503. Usage rows record what happened.
8. **How do tests avoid paying for the AI API?** `LLM_PROVIDER=fake` returns deterministic
   output (hash-based embeddings, registered canned responses). The `openai` code path is tested
   with a stub client.
9. **Why a request id?** To find every log line for one request across services; clients can
   send their own, which we keep only if it's a safe string (log injection).
10. **What does the body size middleware protect against?** Memory exhaustion from huge
    uploads; it checks `Content-Length` and also counts streamed bytes, since the header can lie.

## Exercise

Add a `GET /users/me/sessions` endpoint that returns how many active (not revoked, not
expired) refresh tokens you have. Then notice that `test_matrix_covers_every_route` fails
until you add the route to `ROUTES` in `tests/test_ownership.py` with its expected statuses.
