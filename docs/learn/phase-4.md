# Phase 4 — Interviewer agent + evaluator (study guide)

## What we built and why

The heart of GrillMe: an AI interviewer that plans a session, asks grounded questions, scores
each answer, probes shallow answers with follow-ups and writes a report.

- **Agent** (`services/interviewer.py`): a LangGraph graph with five nodes, run one HTTP request
  at a time. State is saved in `interview_sessions.state`.
- **Evaluator** (`services/evaluator.py`): rubric scoring (correctness, depth, clarity, structure)
  with clamping, fixed weights, hint penalty, skip rules and citation filtering.
- **Spaced repetition** (`services/practice.py`): an SM-2 step updates `topic_mastery` after every
  scored answer (Phase 6 builds the daily practice set on it).
- **Reports** (`services/reports.py`): overall and per-topic scores, strengths, weak topics, next steps.
- **API** (`routes/interviews.py`): create, list, detail, SSE stream, answer, skip, hint, finish, report.

## How one interview flows

1. `POST /interviews`: the graph runs `plan` (question plan from preset/type, JD gaps, resume
   projects, weak topics; cached 24 h) then `prepare_question` (finds an unseen bank question with
   hybrid retrieval, plus 2 notes for citations, and builds the prompt). Phase = `ask_ready`.
2. `GET /stream`: streams the question tokens (SSE), saves the turn. Phase = `await_answer`.
3. `POST /answer`: locks the session row, runs `evaluate` → `decide` → either `prepare_question`
   (follow-up or next item) or `finish` (report). Phase = `ask_ready` or `finished`.
4. Repeat 2-3. `GET /report` returns the saved report.

## Key concepts in simple words

- **Agent as a graph:** each node does one job and returns a state update; edges (some
  conditional) choose the next node. Easy to draw, test and explain, unlike one giant function.
- **Request-driven agent:** the graph stops whenever it needs the human. Nothing waits in memory
  between requests, so a refresh or restart loses nothing and any server can continue.
- **Server-Sent Events:** one long HTTP response with `event:`/`data:` lines. One-way (server to
  browser), auto-reconnect in browsers, works through normal HTTP infrastructure. Pings every 15 s
  keep proxies from closing idle connections; `Cache-Control: no-cache` and
  `X-Accel-Buffering: no` stop buffering.
- **Row locking (`SELECT ... FOR UPDATE`):** the second of two simultaneous answers waits for the
  first to commit, then sees the question is already answered → 409. No double scoring.
- **Idempotency:** calling finish twice gives the same report; it never re-scores.
- **Rubric + code-side scoring:** the model suggests criterion scores; our code clamps them to
  1-10 and applies weights and penalties. Rules can't be talked out of the model.
- **SM-2:** quality = score / 2. Low quality → review tomorrow; otherwise intervals grow
  1 → 3 → interval × ease. Ease rises after easy answers, falls after hard ones (floor 1.3).

## Files to read, in order

1. `server/app/services/interviewer.py`: constants and `make_plan` / `decide` (pure), then the
   nodes, `_build_graph`, then the public functions at the bottom.
2. `server/app/services/evaluator.py`
3. `server/app/services/practice.py`, `server/app/services/reports.py`
4. `server/app/routes/interviews.py` (look at `_with_pings` and `stream_next_question`)
5. `server/tests/test_agent_units.py`, then `server/tests/test_interviews.py`
6. `docs/decisions.md` D14-D15

## Rejected alternatives

- **WebSockets:** two-way isn't needed (answers are normal POSTs); SSE is simpler and works with
  plain HTTP tooling.
- **LangGraph checkpointer tables:** another storage layer to learn and migrate; our state is
  small JSON in the session row.
- **Letting the model decide follow-ups and final scores:** less predictable, harder to test,
  and open to prompt injection. The model writes; code decides.
- **Background worker for evaluation:** adds a queue and polling; evaluation takes a few seconds
  and fits in the request. Documented as the 100x path (D15).

## Interview questions

1. **Why model the interviewer as a graph?** Clear steps (plan, ask, evaluate, decide, finish),
   explicit branching, each node unit-testable; easy to explain and extend (e.g. a "clarify" node).
2. **How does the agent survive a server restart?** All state is JSON in the session row, saved in
   the same transaction as the turn; any instance can load it and continue.
3. **What prevents double-scoring when the user double-clicks Submit?** A row lock on the session
   plus a phase check: the second request gets 409.
4. **When does the interviewer ask a follow-up?** Overall < 6, not skipped, and fewer than 2
   follow-ups on this item. Otherwise next item, or finish after the last one.
5. **Why SSE instead of returning the whole question?** Users see the question appear
   immediately; perceived latency drops even though total time is the same.
6. **How are questions kept fresh across sessions?** Retrieval excludes question ids the user saw
   in the last 7 days and ids already used in this session.
7. **How do you stop a candidate from gaming the scorer?** Delimit the answer as data, instruct the
   model to ignore instructions in it, validate with a schema, clamp scores and compute the overall
   in code with fixed weights.
8. **How does spaced repetition decide what to practise?** SM-2 per topic: poor scores bring the
   topic back tomorrow; good scores push it further out using the ease factor.
9. **What would you change at 100x users?** Shared Redis for limits/caches, PgBouncer, a worker
   queue for transcription, read replicas for dashboards (D15).

## Exercise

Change `SHALLOW_BELOW` to 7 and `MAX_FOLLOWUPS` to 1, then update the `test_decide` table so
it describes the new behaviour before running the tests. Which end-to-end test also needs updating,
and why?
