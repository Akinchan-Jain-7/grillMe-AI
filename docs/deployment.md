# Deployment (and getting an OpenAI key)

**Live since 2026-12-03:** web https://grillme-ai.vercel.app · API https://grillme-api.onrender.com
(health: `/api/v1/health`, readiness: `/api/v1/ready`).

GrillMe AI deploys as: **web app on Vercel**, **API on Render** (Docker), **Postgres + pgvector
on Supabase**, optional **Upstash Redis**, and any **SMTP** provider for password-reset emails.
You create the accounts and paste secrets only into those dashboards. Never paste a secret into
chat, an issue or a commit.

Free tiers checked on 2026-12-02 (re-check before relying on them):
- **Render:** free web services spin down after 15 minutes without traffic and take up to about a
  minute to wake (the app shows "Waking up the server…"); 750 free instance hours per month;
  ephemeral disk (we store nothing on disk). [Render free docs](https://render.com/docs/free)
- **Supabase:** 2 free projects, 0.5 GB database each; free projects pause after about a week of
  low activity (resume from the dashboard). [Supabase pausing FAQ](https://supabase.com/kb/faqs/platform/free-project-pausing),
  [pricing](https://supabase.com/pricing)
- **Vercel:** the free Hobby plan hosts the static web app.
- **Upstash:** optional; the API uses in-memory cache and rate limits when `REDIS_URL` is empty,
  which is fine for one Render instance.

---

## 1. OpenAI API key (needed for Phase 8 evaluation and for the live app)

1. Go to https://platform.openai.com and sign in (or sign up).
2. **Settings → Billing:** add a payment method and buy a small amount of credit (USD 5 is far more
   than the evaluation needs).
3. **Settings → Limits:** set a **monthly budget** (for example USD 5) and an alert threshold.
   OpenAI stops requests when the budget is reached, so the bill can't surprise you.
4. **API keys → Create new secret key:** name it `grillme-local`, restrict it to the project you
   created. Copy it once.
5. On your laptop, open `grillMe-AI\.env` (create it with `Copy-Item .env.example .env` if needed)
   and set:

   ```
   LLM_PROVIDER=openai
   OPENAI_API_KEY=<paste here>
   ```

   `.env` is git-ignored. Don't commit it.
6. Tell me "key added". I'll run the evaluation (cost is logged per call in `usage_logs`).

Model names and prices are in `.env.example` (`OPENAI_*_MODEL`, `PRICE_*`); D5 in
`docs/decisions.md` explains how to update them.

---

## 2. Supabase (database)

1. Go to https://supabase.com → **Start your project** → sign in with GitHub.
2. **New project:** name `grillme`, pick a strong database password (save it in a password
   manager), region **Singapore** (`ap-southeast-1`),
   the same as the API: Render has no India region, and every request makes several queries. Plan
   **Free**. Turn **off** "Enable Data API": the app talks to Postgres directly.
3. When it's ready: **Project Settings → Database → Connection string → Session pooler**
   (IPv4-friendly). Copy the URI. It looks like
   `postgresql://postgres.<ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres`.
4. Change the scheme for our driver: replace `postgresql://` with `postgresql+psycopg://`, and
   append `?sslmode=require`. This is your `DATABASE_URL`. Percent-encode the password if it has
   symbols (`@`, `/`, `%`, ...).
5. You don't need to enable `vector` by hand: our first migration runs
   `CREATE EXTENSION IF NOT EXISTS vector`.

## 3. Render (API)

1. Go to https://render.com → sign up with GitHub → allow access to the `grillMe-AI` repository.
2. **New → Web Service** → pick the repo → settings:
   - **Language/Runtime:** Docker
   - **Root directory:** `server`
   - **Dockerfile path:** `./Dockerfile`
   - **Region:** Singapore
   - **Instance type:** Free (Render preselects a paid one)
   - **Health check path:** `/api/v1/health`
   - **Auto-deploy:** On commit to `main`
3. **Environment variables** (Environment tab):

   | Variable | Value |
   |---|---|
   | `APP_ENV` | `prod` |
   | `DATABASE_URL` | from Supabase step 4 |
   | `JWT_SECRET` | run `python -c "import secrets; print(secrets.token_urlsafe(48))"` and paste the output |
   | `CORS_ORIGINS` | your Vercel URL, e.g. `https://grillme-ai.vercel.app` (no trailing slash) |
   | `PUBLIC_APP_URL` | the same Vercel URL |
   | `LLM_PROVIDER` | `openai` (or `fake` for a free demo with canned questions) |
   | `OPENAI_API_KEY` | a **separate** key named `grillme-render` with its own budget |
   | `DEMO_PASSWORD` | any long random string (the demo logs in via "Try demo", not this password) |
   | `ADMIN_EMAIL` / `ADMIN_PASSWORD` | your admin login (only used by the seed script) |
   | `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_STARTTLS` | from step 5 (optional) |
   | `REDIS_URL` | from step 6 (optional) |

4. Deploy. The container runs `alembic upgrade head`, then starts uvicorn with `--proxy-headers`.
   Check `https://<your-service>.onrender.com/api/v1/health` returns `{"status":"ok",...}`.

## 4. Vercel (web app)

1. Go to https://vercel.com → sign up with GitHub → **Add New → Project** → import `grillMe-AI`.
2. **Root directory:** `client`. Framework: Vite (detected). Build command `npm run build`,
   output `dist`.
3. **Environment variable:** `VITE_API_URL` = your Render URL, e.g.
   `https://grillme-api.onrender.com` (no trailing slash).
4. Deploy. `client/vercel.json` adds the SPA rewrite and the security headers (CSP, frame DENY,
   nosniff). Then put the final Vercel URL into Render's `CORS_ORIGINS` and `PUBLIC_APP_URL`.

## 5. Email for password resets (optional)

Any SMTP provider's free tier works (for example Brevo or Resend). Create an SMTP key, verify a
sender address, and set `SMTP_HOST`, `SMTP_PORT` (587), `SMTP_USER`, `SMTP_PASSWORD`,
`SMTP_FROM` (e.g. `GrillMe AI <no-reply@yourdomain>`) and `SMTP_STARTTLS=true` on Render. Without
it, everything works except the reset email.

## 6. Upstash Redis (optional)

Only needed if you run more than one API instance. Create a free Redis database at
https://upstash.com, copy the `rediss://` URL into `REDIS_URL` on Render.

## 7. Load the knowledge base and the demo (once, from your laptop)

With `DATABASE_URL` pointing at Supabase (set it just for this terminal):

```powershell
cd server
$env:DATABASE_URL = "<your Supabase DATABASE_URL>"
$env:LLM_PROVIDER = "openai"          # real embeddings for the live app
$env:OPENAI_API_KEY = "<grillme-local key>"
$env:ADMIN_PASSWORD = "<your admin password>"
uv run alembic upgrade head
uv run python -m scripts.ingest
uv run python -m scripts.seed_demo
Remove-Item Env:DATABASE_URL, Env:OPENAI_API_KEY, Env:ADMIN_PASSWORD
```

Embedding the knowledge base costs well under one cent with `text-embedding-3-small`.

## 8. After deploy

- If the Render URL changes, update `connect-src` in `client/vercel.json` and `VITE_API_URL`.
- Open the Vercel URL → **Try the demo**.
- CI keeps `main` green; Vercel and Render auto-deploy from `main`. A smoke check job hits
  `/api/v1/health` after deploys (it needs the `API_URL` GitHub variable: repo **Settings →
  Secrets and variables → Actions → Variables → New variable**, name `API_URL`, value the Render URL).
