# Phase 7 — Hardening + end-to-end tests (study guide)

## What we built and why

Confidence that the whole product works, keeps working, and fails gracefully:

- **Playwright journeys** (`client/e2e/journeys.spec.ts`) run in a real Chromium against the full
  Docker stack with the free fake AI provider:
  1. register → upload resume → paste JD → match ring + gaps → HR interview → report
  2. "Try the demo" → dashboard → answer a daily practice question
  3. delete account → you're signed out and can't log back in
  4. accessibility: axe finds no serious/critical WCAG A/AA issues on 5 key screens
  5. responsive: no horizontal scrolling at 375 / 768 / 1280 px on 5 app screens
- **A CI job** that builds the stack, loads the knowledge base and demo, and runs the journeys.
- **Coverage gate:** the server suite must stay at ≥ 90% overall and ≥ 80% on `services/`.
- **A security and resilience review** against brief §4 (table below).

## What the review and the e2e run found (and fixed)

| Finding | Fix | Guard |
|---|---|---|
| Light-mode accent orange on white was 3.6:1 (fails WCAG AA 4.5:1) | accent → orange-700, status colours darkened | axe test |
| Header overflowed by 29 px on a 375 px phone | icon-only logo + tighter nav padding on phones | responsive e2e test |
| After deleting an account the app landed on /login, not the home page | full-page redirect after clearing tokens | delete-account e2e test |
| "Export my data" didn't include practice answers | added `practice_attempts` to the export | `test_export_includes_every_user_owned_table` (checks every user-owned table) |

## Security review against §4

| Requirement | Where | Evidence |
|---|---|---|
| argon2id, pinned HS256, 15-min access / 7-day refresh, single-use rotation, reuse revokes all, dummy-hash timing safety, uniform login errors | `security.py`, `routes/auth.py` | `test_auth.py` |
| Single-use 30-min reset tokens, only hashes stored, always-202 forgot | `security.py`, `routes/auth.py` | `test_reset_password_flow`, `test_forgot_password_is_202_for_known_and_unknown` |
| User reloaded every request; admin check; ownership on every query; 404 for others' data | `deps.py` | `test_ownership.py` (every route × 4 roles, fails if a route is missing) |
| Rate limits: login IP + email, register, forgot, answer, audio, daily sessions; 429 + Retry-After | `deps.py`, routes | `test_rate_limit.py`, `test_daily_limit_and_validation` |
| Unknown fields → 422; resume magic bytes + 5 MB; JD ≤ 15k; audio magic bytes + 10 MB | schemas, `parser.py`, `speech.py` | `test_parser_matcher.py`, `test_validate_audio` |
| Double answer → 409 via row lock; idempotent finish | `interviewer.py` | `test_concurrent_answers_only_one_wins`, `test_finish_is_idempotent_and_report_rules` |
| Timeouts + retries with backoff/jitter; friendly 503; SSE pings; waking-up banner | `llm.py`, `routes/interviews.py`, `lib/api.ts` | `test_with_retries_*`, `test_ai_outage_during_scoring_keeps_the_question_open`, `test_stream_reports_ai_errors` |
| CORS allow-list, nosniff, frame DENY, no-referrer, API CSP, HSTS in prod, body limit, prod refuses default JWT secret | `middleware.py`, `main.py`, `config.py` | `test_system.py` |
| Client CSP, no raw HTML (lint rule), safe markdown | `nginx.conf`, `eslint.config.js` | header check in compose, ESLint in CI |
| Prompt injection: delimited data, system rules, schema validation, clamped scores | `llm.py`, `parser.py`, `evaluator.py` | `test_injection_attempt_does_not_raise_the_score`, `test_documents_are_sent_as_delimited_untrusted_data` |
| Request id on every log line and response; /health, /ready; usage rows per AI call | `middleware.py`, `routes/system.py`, `llm.py` | `test_request_id_generated_and_echoed`, `test_ready_*`, `test_embed_uses_cache_and_logs_usage` |
| Never log user text; audio never stored; export; delete cascades | access log, `speech.py`, `routes/users.py` | `test_export_*`, `test_delete_me_cascades` |
| Secrets only in env; gitleaks over full history | `.env.example`, CI | `gitleaks` job |

## Key concepts in simple words

- **End-to-end test:** drives the real UI in a real browser against the real API and database,
  like a user would. Slower than unit tests, so we keep a few high-value journeys.
- **Role- and label-based selectors:** `getByRole('button', { name: 'Start interview' })` finds
  elements the way assistive technology does, so the tests also check accessibility.
- **axe:** an automated accessibility checker (contrast, labels, landmarks, ARIA). It catches
  roughly a third to half of issues; keyboard and screen-reader checks are still manual.
- **Contrast ratio:** WCAG AA needs 4.5:1 for normal text. Orange-600 on white is 3.6:1, so we
  use orange-700 (5.2:1) in light mode.
- **Resilience:** the failure path is designed, not accidental: a failed AI call rolls back the
  request transaction, so the user's question stays open and they can resubmit.
- **Coverage gate:** CI fails if coverage drops, so new code arrives with tests.

## Files to read, in order

1. `client/playwright.config.ts`, then `client/e2e/journeys.spec.ts`
2. The `e2e` job in `.github/workflows/ci.yml`
3. `client/src/index.css` (the colour tokens) and `client/src/app/layouts.tsx`
4. `server/tests/test_interviews.py::test_ai_outage_during_scoring_keeps_the_question_open`
5. `server/tests/test_users.py::test_export_includes_every_user_owned_table`

## Rejected alternatives

- **Cypress:** good, but Playwright runs multiple browsers, has built-in auto-waiting, and has
  first-class axe integration and parallelism.
- **Mocking the API in e2e:** faster, but would miss real integration bugs (like the `.local`
  emails in Phase 6); the fake AI provider keeps the real stack free and deterministic.
- **Visual snapshot tests:** brittle across fonts and OS; we assert behaviour and accessibility.

## Interview questions

1. **What's the difference between unit, integration and e2e tests here?** Unit: pure functions
   (`decide`, `rrf`, `compute_match`). Integration: API + real Postgres via httpx. E2E: browser →
   nginx → API → Postgres with Playwright.
2. **How do you keep e2e tests stable?** Role/label selectors, Playwright's auto-waiting
   expectations, deterministic fake AI, unique emails per run, one retry in CI.
3. **How do you test accessibility automatically?** axe-core in Playwright on key screens, failing
   on serious/critical violations; plus semantic HTML and labelled controls.
4. **What happens if OpenAI goes down mid-interview?** Retries with backoff; then a 503 with a
   friendly message; the transaction rolls back, so the answer can be resubmitted.
5. **How do you know every route is protected?** The ownership matrix test enumerates the OpenAPI
   routes and fails if any route lacks an expected-status row for all four roles.
6. **Why did an e2e test catch a bug unit tests missed?** The delete flow involved routing, auth
   state and a guard racing each other; only the real browser showed it.
7. **What does the coverage gate protect, and what doesn't it?** It stops untested code from
   landing; it doesn't prove the tests assert the right things (review still matters).
8. **How would you load-test this?** k6 or Locust against a staging stack with the fake
   provider, ramping concurrent interviews and watching p95 latency, DB connections and errors.

## Exercise

Add a Playwright journey for "forgot password": request a reset, read the email from Mailpit's
API (`http://127.0.0.1:8025/api/v1/messages`), open the link, set a new password, and log in.
