# API

Base URL: `/api/v1`. Interactive docs (Swagger UI): https://grillme-api.onrender.com/docs (live; the
free server may take about a minute to wake up) or `http://127.0.0.1:8000/docs` (local).

Conventions:
- Auth: `Authorization: Bearer <access_token>` (15 min). Renew with `POST /auth/refresh`.
- Request bodies reject unknown fields (422). Validation errors never echo your input back.
- Errors are `{"detail": "..."}` with 401 / 403 / 404 / 409 / 413 / 422 / 429 / 503.
- Every response carries `X-Request-ID` (yours is kept if it matches `[A-Za-z0-9._-]{1,64}`).
- The shared demo account can't change its account settings, or add or delete resumes and jobs (403).
- Lists take `limit` (1-100, default 20) and `offset`, and return
  `{items, total, limit, offset}`.

## Auth and account (Phase 1)

| Method & path | Auth | Notes |
|---|---|---|
| GET `/health` | public | liveness, no DB access |
| GET `/ready` | public | DB (and Redis if configured); 503 when degraded |
| POST `/auth/register` | public | 201 + token pair; 409 if email exists; 5/hour per IP |
| POST `/auth/login` | public | same 401 for every failure; 10/min per IP + 5/min per email |
| POST `/auth/refresh` | public | single-use rotation; reusing an old token revokes all sessions |
| POST `/auth/logout` | public | revokes the given refresh token; always 204 |
| POST `/auth/forgot-password` | public | always 202; email with a 30-min single-use link; 3/hour per email |
| POST `/auth/reset-password` | public | 202 on success, 400 if the link is invalid, expired or used; logs out all devices |
| GET `/users/me` | user | |
| PATCH `/users/me` | user | `{full_name}` |
| POST `/users/me/password` | user | needs current password; logs out other devices |
| GET `/users/me/export` | user | all your data as JSON |
| DELETE `/users/me` | user | deletes the account and everything it owns |

## Resumes, jobs, matches (Phase 3)

| Method & path | Auth | Notes |
|---|---|---|
| POST `/resumes` | user | multipart `file`; PDF/DOCX by magic bytes (else 415), max 5 MB (413); 201 with parsed skills/projects/experience/education |
| GET `/resumes` | user | paginated, newest first, without `raw_text` |
| GET `/resumes/{id}` | owner | includes `raw_text`; anyone else gets 404 |
| DELETE `/resumes/{id}` | owner | also deletes its matches |
| POST `/jobs` | user | `{text (50-15000 chars), title?, company?}`; 201 with required / nice-to-have skills |
| GET `/jobs`, GET/DELETE `/jobs/{id}` | owner | same pattern as resumes |
| POST `/matches` | owner of both | `{resume_id, jd_id}`; score 0-100, matched/missing skills, 3-line summary; same pair returns the same match (cached) |
| GET `/matches/{id}` | owner | |

## Interviews (Phase 4)

| Method & path | Auth | Notes |
|---|---|---|
| POST `/interviews` | user | `{preset}` or `{type, role, difficulty, num_questions}`, optional `resume_id`, `jd_id`; plans the questions; 429 + `Retry-After` over the daily limit; 422 for deep-dive without resume projects |
| GET `/interviews` | user | paginated, newest first |
| GET `/interviews/{id}` | owner | progress + turns so far |
| GET `/interviews/{id}/stream` | owner | **SSE**: `token`... then `question` `{turn_id, index, question, is_followup, progress}`, then `done`; `error` if the AI fails; `ping` every 15 s when idle; re-sends the open question after a refresh |
| POST `/interviews/{id}/answer` | owner | `{text}` (1-6000 chars) → `{evaluation: {overall, scores, feedback, ideal_answer, citations}, status, progress}`; 409 if already answered; 30/min per user |
| POST `/interviews/{id}/skip` | owner | scores 0, never triggers a follow-up |
| POST `/interviews/{id}/hint` | owner | one hint per question (−1 point); 409 for a second hint |
| POST `/interviews/{id}/finish` | owner | idempotent; returns the report |
| GET `/interviews/{id}/report` | owner | 409 until finished |

Typical client loop: `POST /interviews` → `GET /stream` → `POST /answer` → `GET /stream` → ... until
`status` is `finished` → `GET /report`.

### Live (spoken) interviews

Create with `live: true`; `progress.live` tells the client which room to open. Differences:

| Method & path | Auth | Notes |
|---|---|---|
| GET `/interviews/{id}/stream` | owner | `question` also carries `reaction` (what the interviewer says first); when nothing is left to ask it sends `closing` `{text}` instead, and `progress.phase` is `wrap_up` |
| GET `/interviews/{id}/speech` | owner | the interviewer's current line, streamed while it is generated as raw PCM (24 kHz, 16-bit, mono); **204** with the fake provider (use the browser's voice); 409 if there is nothing to say; 20/min per user |
| POST `/interviews/{id}/answer`, `/answer-audio`, `/skip` | owner | `evaluation` is `null`: no scores during the conversation |
| POST `/interviews/{id}/finish` | owner | scores every answer at once, then builds the report; if some scores fail it returns 503, keeps the rest, and a retry only scores what's missing |

Live client loop: `GET /stream` → `GET /speech` → `POST /answer-audio` → ... → `closing` → `POST /finish`.

## Practice, dashboard, admin, voice, demo (Phase 6)

| Method & path | Auth | Notes |
|---|---|---|
| POST `/interviews/{id}/answer-audio` | owner | multipart `file` (WebM/Ogg/WAV/M4A/MP3 by magic bytes, else 415; max 10 MB, 413); transcribed in memory, scored like `/answer`; response includes `transcript`; 10/min per user |
| GET `/interviews/presets` | user | the presets from `knowledge/presets.json` |
| GET `/practice/today` | user | `{date, items: [{question_id, topic, difficulty, text, attempt?}]}`; 5 questions, same all day (IST) |
| POST `/practice/{question_id}/answer` | user | `{text}`; only questions in today's set (else 404); once per day (409) |
| GET `/dashboard` | user | `{score_trend, mastery, sessions_this_week, streak_days, recent}` |
| GET `/admin/usage?days=14` | admin | calls, tokens, cost, cache-hit rate per day and per feature (1-90 days); 403 for non-admins |
| POST `/admin/reingest` | admin | re-ingests `knowledge/`, embeds only changes, bumps `kb_version` |
| POST `/auth/demo` | public | logs into the seeded demo account (404 if not seeded); rate-limited per IP |

The demo account (`is_demo`) cannot change its profile or password or delete itself (403), and has
its own daily interview limit (`DEMO_MAX_SESSIONS_PER_DAY`).
