# Phase 6 — Voice, practice, dashboard, settings, admin (study guide)

## What we built and why

Everything around the core interview that makes the product feel complete:

- **Voice answers:** a MediaRecorder button in the interview room (max 2 minutes). The server
  checks the audio by magic bytes and size, transcribes it in memory, and scores it like text.
- **Practice mode:** 5 questions a day from your due/weakest topics (spaced repetition), never one
  you saw in the last 7 days; each answer is scored and updates topic mastery.
- **Dashboard:** score trend, topic mastery chart, interviews this week, day streak, recent sessions.
- **History:** every interview, paginated.
- **Settings:** profile, change password, export my data (JSON download), delete account with a
  typed "DELETE" confirmation.
- **Admin:** AI calls, tokens, cost and cache-hit rate per day and per feature, plus a re-ingest
  button. Only admins see the link; the API returns 403 to everyone else.
- **Demo:** `scripts/seed_demo.py` creates an admin and a realistic demo account; "Try demo" on the
  landing page logs straight into it.

## Key concepts in simple words

- **MediaRecorder:** the browser API that records microphone audio into chunks (WebM/Opus in
  Chrome, MP4 in Safari). We stop it automatically at 2 minutes and upload one blob.
- **Validating audio:** like resumes, never trust the file name: WebM starts with the EBML bytes
  `1A 45 DF A3`, Ogg with `OggS`, WAV with `RIFF....WAVE`, MP4 has `ftyp` at byte 4.
- **Spaced repetition (SM-2):** each topic has an ease factor and an interval. Good answers push
  the next review further away; poor ones bring it back tomorrow. The daily set picks due topics
  first, then the weakest.
- **Caching with a natural expiry:** the daily set is cached under
  `practice:<user>:<date in IST>` with a TTL that ends at midnight IST, so it changes exactly once
  a day without any cleanup job.
- **Aggregation in SQL:** the admin page uses `GROUP BY date_trunc('day', created_at)` with
  `COUNT`, `SUM` and a filtered count for cache hits, so the database does the maths.
- **Streak:** the set of days (in IST) with any activity; count back from today (or yesterday, so
  the streak isn't lost before you practise today).
- **Typed confirmation:** destructive actions (delete account) require typing a word, which
  prevents accidental clicks.

## Files to read, in order

1. `server/app/services/practice.py` (bottom half: daily set and answer)
2. `server/app/routes/practice.py`, `dashboard.py`, `admin.py`
3. `server/app/services/reports.py` (bottom half: dashboard, streak, usage)
4. `server/app/services/speech.py` and the `answer-audio` route in `routes/interviews.py`
5. `server/scripts/seed_demo.py` and the `/auth/demo` route in `routes/auth.py`
6. `server/tests/test_practice_dashboard.py`
7. `client/src/features/interview/VoiceRecorder.tsx`, then `features/practice`, `dashboard`,
   `settings`, `admin`
8. `docs/decisions.md` D18

## Rejected alternatives

- **Storing practice answers inside interview sessions:** would mix two features and complicate
  reports; a small `practice_attempts` table is clearer.
- **Shipping the demo password in the web app:** anyone could read it; a dedicated demo-login
  endpoint avoids secrets in the client.
- **Server-side audio duration checks with ffmpeg:** a large dependency for a small benefit; the
  recorder caps duration and the server caps size.
- **Running real interviews to seed the demo:** costs money and isn't deterministic.

## Interview questions

1. **How does practice pick questions?** Due topics first, then the weakest by mastery score,
   then defaults; one unseen bank question per topic via hybrid retrieval with a 7-day exclusion.
2. **Why cache the daily set until midnight IST?** So it stays stable all day and refreshes daily
   without a cron job; the TTL is computed from the current time.
3. **How do you handle voice answers safely?** Validate type by magic bytes, cap the size, keep
   audio in memory only, transcribe, then reuse the text-answer flow (same scoring rules).
4. **How is the streak computed?** Collect activity days in the user's timezone and count
   consecutive days backwards from today or yesterday.
5. **How does the admin page get its numbers?** SQL aggregation over `usage_logs` (calls, tokens,
   cost, cache-hit rate by day and feature); every AI call writes one row.
6. **Why does "Try demo" not use a password?** No secret in the client; the server logs into the
   one demo account, which is read-only for account changes and rate-limited.
7. **Why 403 for admin routes but 404 for other users' resumes?** Admin routes are known
   endpoints, so hiding them gains nothing; a resume id is private data whose existence shouldn't leak.
8. **How is account deletion made safe?** Typed confirmation in the UI, and the database cascades
   delete every row the user owns in one statement.

## Exercise

Add a "Retry" button to answered practice cards that is enabled only the next day, and write a
server test showing the same question can't be answered twice on the same day (409) but appears
again only after 7 days.
