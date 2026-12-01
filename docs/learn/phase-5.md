# Phase 5 — Frontend core + MVP (study guide)

## What we built and why

The web app (`client/`, package `grillme-web`) that turns the API into a product:

- **Landing, sign-up, login, forgot/reset password** pages.
- **App shell** with lazy-loaded routes, an auth guard and friendly 404/error pages.
- **Dashboard** with recent interviews and a start button.
- **Setup**: drag-and-drop resume upload, JD textarea, match score ring with matched/missing
  skill chips, presets or a custom round.
- **Interview room**: the question streams in (SSE), a timer, text answer, one hint, skip,
  feedback card after each answer (scores, bullets, ideal-answer outline with sources), read-aloud
  toggle, end-interview confirmation.
- **Report**: overall score ring, score-by-topic bar chart, strengths/weak topics/next steps,
  per-question accordion.
- **Typed API client** generated from the server's OpenAPI schema, with token refresh.
- **Container**: static build served by unprivileged nginx with security headers and CSP.

## Key concepts in simple words

- **Generated API types:** `scripts/export_openapi.py` writes the server's OpenAPI schema to
  `client/openapi.json`; `openapi-typescript` turns it into `schema.d.ts`; `openapi-fetch` uses
  those types, so calling `/interviews/{id}/answer` with the wrong body is a compile error. CI
  regenerates both files and fails if they differ from what's committed (drift check).
- **Server state vs UI state:** TanStack Query owns everything that comes from the API (caching,
  retries, refetching, loading/error states). React `useState` only holds UI state (the text
  you're typing, which preset is selected). No global store needed.
- **Token refresh:** the access token is in memory; on a 401 the client calls `/auth/refresh`
  once (concurrent requests share that one call), retries the original request, and logs out if
  refresh fails.
- **Reading SSE with fetch:** the browser's `EventSource` can't send an `Authorization` header,
  so `lib/sse.ts` reads the response body stream and splits it on blank lines into events.
- **Lazy routes / code splitting:** each page is a separate JS chunk loaded on demand, so the
  landing page doesn't download the chart library.
- **Content-Security-Policy:** the browser only runs scripts from our own origin and only talks to
  our API. Even if an attacker injected HTML, inline scripts wouldn't run.
- **Accessibility basics:** labels on every input, `aria-live` regions for streamed questions and
  feedback, focus outlines, a progress bar with values, screen-reader text on skill chips.

## Files to read, in order

1. `client/src/main.tsx`, `src/app/router.tsx`, `src/app/guards.tsx`, `src/app/layouts.tsx`
2. `client/src/lib/auth.ts`, then `src/lib/api.ts`, then `src/lib/sse.ts`
3. `client/src/features/setup/SetupPage.tsx`
4. `client/src/features/interview/InterviewPage.tsx`
5. `client/src/features/report/ReportPage.tsx`
6. `client/src/components/ui/*` (start with `button.tsx` and `score-ring.tsx`)
7. `client/Dockerfile`, `client/nginx.conf`, the `client` and `api-types` jobs in `.github/workflows/ci.yml`
8. `docs/decisions.md` D16-D17

## Rejected alternatives

- **Redux / Zustand global store:** almost all state is server state; TanStack Query already
  caches it. A store would duplicate it and go stale.
- **Hand-written fetch wrappers with manual types:** they drift from the API silently; generated
  types make drift a CI failure.
- **WebSockets for streaming:** SSE over fetch is enough for one-way question streaming.
- **Next.js / SSR:** the app is behind a login and doesn't need SEO; a static SPA is simpler to host.
- **Refresh token in a cookie today:** needs a shared custom domain (D16 explains the path).

## Interview questions

1. **How does your SPA keep users logged in across reloads?** The refresh token in localStorage
   is exchanged for a new access token at startup and on any 401; tokens rotate on every refresh.
2. **What's the XSS risk of localStorage and how do you reduce it?** Any injected script can read
   it. Strict CSP, React escaping, banning raw HTML, safe markdown, and refresh-token rotation
   with reuse detection.
3. **Why generate the API client?** One source of truth (the server's schema); type errors catch
   breaking API changes at build time; CI fails on drift.
4. **How do you stream the question to the browser?** SSE: the server writes `event:`/`data:`
   blocks; the client reads the fetch body stream and appends `token` chunks to the UI.
5. **Why TanStack Query?** Caching, deduplication, retries, background refetch and loading/error
   states for free, keyed by the request.
6. **How do you avoid a burst of 401s on reload?** Refresh once before the first render, and make
   concurrent refreshes share one promise (single-flight).
7. **What does the nginx container do that Vite's dev server doesn't?** Serves the built files,
   falls back to `index.html` for client routes, adds security headers/CSP, caches hashed assets.
8. **How do you make the interview room accessible?** Labelled controls, keyboard shortcuts,
   `aria-live` for new questions/feedback, visible focus, a labelled progress bar.

## Exercise

Add a "Copy question" button next to the timer in `InterviewPage.tsx` that copies the current
question with `navigator.clipboard.writeText` and shows a `sonner` toast. Then add a Vitest test
for any small helper you extract.
