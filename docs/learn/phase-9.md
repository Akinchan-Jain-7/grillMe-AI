# Phase 9 — Production deployment + polish (study guide)

> Status: the polish and deployment preparation are done; the deploy itself waits for the
> owner's Supabase / Render / Vercel accounts (`docs/deployment.md`).

## What we built and why

- **Deployment config:** `client/vercel.json` (SPA rewrite, long caching for hashed assets,
  security headers and CSP), the API's Dockerfile already runs `alembic upgrade head` and uvicorn
  with `--proxy-headers`, and a CI `deploy-smoke` job polls `/api/v1/health` after pushes to main.
- **Deployment guide:** click-by-click accounts, every environment variable, an OpenAI budget, and
  how to load the knowledge base and demo into Supabase from a laptop.
- **Stretch goals:** shareable read-only report links (signed, expiring) and a light/dark/system
  theme toggle.
- **Docs:** recruiter-first README, architecture diagrams, `INTERVIEW_GUIDE.md`.

## Key concepts in simple words

- **SPA rewrite:** every path that isn't a file (like `/app/report/123`) must return
  `index.html` so the React router can handle it; otherwise a refresh gives a 404.
- **Session pooler (Supabase):** a connection pooler in front of Postgres that works over IPv4 and
  keeps the number of real database connections small. In transaction mode, server-side prepared
  statements must be off (we already set `prepare_threshold=None`).
- **Cold starts:** free hosts stop idle containers; the first request wakes them (up to a minute).
  The client detects slow requests and shows "Waking up the server…".
- **Signed links (JWT):** the server signs `{interview id, expiry}` with its secret; anyone can
  read the link, but nobody can change it or make a new one without the secret.
- **Smoke test:** the smallest check that a deploy is alive (`/health` answers), run automatically
  after each deploy.

## Files to read, in order

1. `docs/deployment.md`
2. `client/vercel.json`, `server/Dockerfile`, the `deploy-smoke` job in `.github/workflows/ci.yml`
3. `server/app/security.py` (share tokens at the bottom) and `GET /interviews/shared/{token}`
4. `client/src/features/report/ReportView.tsx`, `SharedReportPage.tsx`, `client/src/lib/theme.ts`
5. `docs/learn/INTERVIEW_GUIDE.md`

## Rejected alternatives

- **Storing share links in a table:** allows revoking one link, but adds a table and cleanup; a
  signed, expiring token is enough here (deleting the interview revokes it).
- **Kubernetes / a VPS:** far more to operate than managed free tiers for this scale.
- **Keeping the API awake with a cron ping:** wastes free hours; the waking-up state is honest.

## Interview questions

1. **How is the app deployed?** Static React build on Vercel; the API as a Docker web service on
   Render that migrates on start; Postgres with pgvector on Supabase via the session pooler;
   secrets only in the hosts' dashboards.
2. **How do you avoid downtime from schema changes?** Migrations run before the new version
   starts; keep them backward compatible (add columns first, remove later).
3. **How do share links work and how would you revoke one?** A signed JWT with an expiry; to
   revoke individual links you'd add a denylist table or store link ids.
4. **What happens on a cold start?** The first request takes up to a minute; the client shows a
   waking-up banner; later requests are fast until the service idles again.
5. **How do you know a deploy worked?** CI's smoke job polls `/health`; `/ready` also checks the
   database.
6. **What's your rollback plan?** Redeploy the previous image or revert the commit on main;
   migrations are additive so the old version still runs.

## Exercise

Add a "Revoke all share links" button: store a `share_epoch` integer on the session, put it in the
token, increment it on revoke, and reject tokens with an old epoch. Write the tests first.
