# Architecture

```
Browser (React SPA)               <- Phase 5
   |  REST (JSON) + SSE
   v
FastAPI  (server/app)
   |- middleware.py  request id + JSON access log -> security headers -> CORS -> body limit
   |- routes/        thin: validate -> auth/ownership -> call service -> response schema
   |- deps.py        DB session, current_user (loaded from DB every request), admin, rate limits
   |- security.py    argon2id, JWT (HS256 pinned), refresh rotation, reset tokens
   |- services/      business logic as plain async functions
   |    |- llm.py    the only code that calls the AI provider (openai | fake)
   |    |- speech.py speech-to-text + interviewer voice (openai | fake)
   |    |- cache.py  Redis or in-memory, fail-open
   |    `- mail.py   SMTP (Mailpit locally)
   v
PostgreSQL + pgvector
```

Request lifecycle for `GET /api/v1/users/me`:

1. `RequestContextMiddleware` assigns a request id and starts a timer.
2. `SecurityHeadersMiddleware` adds nosniff / frame DENY / CSP to the response.
3. CORS checks the `Origin` against `CORS_ORIGINS`; the body-size middleware enforces the limit.
4. FastAPI resolves dependencies: `get_db` opens a session, `current_user` decodes the access
   token (algorithm pinned, type must be `access`) and loads the user row; inactive means 401.
5. The route returns a Pydantic schema; one JSON access-log line is written with the request
   id, status and duration (never bodies or query strings).

Design rules: routes are thin, services own transactions (they call `commit()`), the API holds
no state between requests (Redis is required only when running several instances), and every
external AI call goes through `services/llm.py` with timeouts, retries and usage logging.

## System diagram

```mermaid
flowchart LR
  subgraph Client["Browser: React SPA (Vercel / nginx)"]
    UI[Pages: setup, interview room, report,<br/>practice, dashboard, settings, admin]
    API_TS[lib/api.ts<br/>typed client + token refresh]
    SSE_TS[lib/sse.ts<br/>SSE over fetch]
  end
  subgraph Server["FastAPI (Docker, Render)"]
    MW[middleware: request id, JSON logs,<br/>security headers, body limit, CORS]
    R[routes: auth, users, resumes, jobs, matches,<br/>interviews, practice, dashboard, admin, system]
    S[services: parser, matcher, retriever,<br/>interviewer (LangGraph), evaluator,<br/>practice, reports, mail]
    P[llm.py / speech.py<br/>openai or fake + retries + usage logs]
    C[cache.py<br/>Redis or memory]
  end
  DB[(PostgreSQL + pgvector)]
  OAI[OpenAI]
  UI --> API_TS --> MW
  UI --> SSE_TS --> MW
  MW --> R --> S
  S --> P --> OAI
  S --> C
  S --> DB
```

## One interview answer, end to end

```mermaid
sequenceDiagram
  participant U as Browser
  participant A as API
  participant G as LangGraph agent
  participant DB as Postgres
  participant AI as LLM (openai | fake)
  U->>A: POST /interviews/{id}/answer {text}
  A->>DB: SELECT session FOR UPDATE (phase must be await_answer)
  A->>G: run(entry="answer", state)
  G->>AI: evaluate (rubric, answer as delimited data)
  G->>G: clamp + weight scores, decide: follow-up / next / finish
  G->>DB: save turn scores, mastery, new state (same transaction)
  A-->>U: evaluation + progress
  U->>A: GET /interviews/{id}/stream
  A->>AI: stream next question tokens
  A-->>U: SSE token... question, done
  A->>DB: save the new turn
```
