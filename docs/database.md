# Database

PostgreSQL 17 + pgvector. All schema changes go through Alembic migrations in
`server/alembic/versions/`. Models live in `server/app/models.py`.

Conventions: UUID primary keys (`gen_random_uuid()`), `timestamptz` in UTC, named
constraints (`ck_`, `uq_`, `fk_`, `ix_`), every user-owned table cascades on user delete.

```mermaid
erDiagram
    users ||--o{ refresh_tokens : "has"
    users ||--o{ password_resets : "has"
    users ||--o{ resumes : "uploads"
    users ||--o{ job_descriptions : "pastes"
    users ||--o{ matches : "owns"
    users ||--o{ interview_sessions : "runs"
    users ||--o{ topic_mastery : "tracks"
    users |o--o{ usage_logs : "SET NULL on delete"
    resumes ||--o{ matches : "scored in"
    job_descriptions ||--o{ matches : "scored in"
    resumes |o--o{ interview_sessions : "grounds"
    job_descriptions |o--o{ interview_sessions : "grounds"
    interview_sessions ||--o{ turns : "contains"

    users {
        uuid id PK
        varchar email UK "lower-case (CHECK)"
        varchar full_name
        varchar password_hash "argon2id"
        varchar role "user or admin (CHECK)"
        bool is_active
        bool is_demo
        timestamptz created_at
    }
    refresh_tokens {
        uuid jti PK
        uuid user_id FK
        timestamptz expires_at
        timestamptz revoked_at
    }
    password_resets {
        uuid id PK
        uuid user_id FK
        varchar token_hash UK "sha256, never the token"
        timestamptz expires_at
        timestamptz used_at
    }
    resumes {
        uuid id PK
        uuid user_id FK
        varchar file_name
        text raw_text
        jsonb parsed
    }
    job_descriptions {
        uuid id PK
        uuid user_id FK
        varchar title
        varchar company
        text raw_text
        jsonb parsed
    }
    matches {
        uuid id PK
        uuid user_id FK
        uuid resume_id FK
        uuid jd_id FK
        int score "0-100 (CHECK)"
        text_array matched_skills
        text_array missing_skills
        text summary
    }
    knowledge_chunks {
        uuid id PK
        varchar topic
        varchar source
        text content
        varchar content_hash UK
        vector embedding "1536, HNSW cosine"
        tsvector tsv "generated, GIN"
        int kb_version
    }
    questions {
        uuid id PK
        varchar topic
        varchar difficulty "easy, medium, hard"
        text_array role_tags
        text text
        text_array key_points
        varchar content_hash UK
        vector embedding "1536, HNSW cosine"
        tsvector tsv "generated, GIN"
        int kb_version
    }
    interview_sessions {
        uuid id PK
        uuid user_id FK
        uuid resume_id FK "nullable"
        uuid jd_id FK "nullable"
        varchar type "technical, hr, mixed, deep_dive"
        varchar role
        varchar difficulty
        int num_questions "1-20"
        varchar status "active, finished, abandoned"
        jsonb state "agent state"
        float overall_score
        jsonb report
    }
    turns {
        uuid id PK
        uuid session_id FK
        int index "UNIQUE with session_id"
        text question
        bool is_followup
        text_array source_ids
        text answer_text
        varchar answer_mode "text or voice"
        bool used_hint
        bool skipped
        jsonb scores
        text feedback
        text ideal_answer
    }
    topic_mastery {
        uuid id PK
        uuid user_id FK
        varchar topic "UNIQUE with user_id"
        float score
        int attempts
        float ease
        int interval_days
        timestamptz due_at
    }
    usage_logs {
        uuid id PK
        uuid user_id FK "nullable"
        varchar feature
        varchar model
        int prompt_tokens
        int completion_tokens
        float cost_usd
        int latency_ms
        bool cache_hit
    }
```

## Indexes and why

| Index | Serves |
|---|---|
| `(user_id, created_at)` on resumes, job_descriptions, matches, interview_sessions | "my items, newest first" lists with pagination |
| `refresh_tokens(user_id)` | revoke all of a user's sessions (reuse detection, password change) |
| HNSW `vector_cosine_ops` on `embedding` | approximate nearest-neighbour search for RAG |
| GIN on generated `tsv` | full-text search half of hybrid retrieval |
| `questions(topic, difficulty)` | retrieval filters |
| `topic_mastery(user_id, due_at)` | "which topics are due for practice today" |
| `usage_logs(created_at)`, `(user_id, created_at)` | admin usage charts over the last N days |

## Commands (PowerShell, from `server/`)

```powershell
uv run alembic upgrade head          # apply migrations to DATABASE_URL
uv run alembic downgrade -1          # undo the last migration
uv run alembic revision --autogenerate -m "describe change"
uv run alembic check                 # fails if models and migrations disagree (CI runs this)
```
