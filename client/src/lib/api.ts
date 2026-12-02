/**
 * Typed API client generated from the server's OpenAPI schema (`schema.d.ts`).
 * - Adds the access token to every request.
 * - On 401: refresh once (single-flight), retry the request, else log out.
 * - Tracks slow requests so the UI can say "Waking up the server…" (free hosts sleep).
 */
import createClient, { type Middleware } from 'openapi-fetch'
import { useQuery } from '@tanstack/react-query'
import { useSyncExternalStore } from 'react'

import { clearTokens, getAccessToken, getRefreshToken, setTokens, type TokenPair } from './auth'
import type { components, paths } from './schema'

export type Schemas = components['schemas']

export const API_URL =
  (import.meta.env.VITE_API_URL as string | undefined) ?? 'http://127.0.0.1:8000'
export const API_BASE = `${API_URL}/api/v1`
const SLOW_MS = 2500
const AWAKE_MS = 5 * 60_000 // a server that answered this recently isn't asleep, just busy

// --- "waking up" tracking ----------------------------------------------------------------

let slowCount = 0
let lastResponseAt = -Infinity
const slowListeners = new Set<() => void>()
function setSlow(delta: number): void {
  slowCount = Math.max(0, slowCount + delta)
  slowListeners.forEach((l) => {
    l()
  })
}
export function useServerWaking(): boolean {
  return (
    useSyncExternalStore(
      (l) => {
        slowListeners.add(l)
        return () => slowListeners.delete(l)
      },
      () => slowCount,
    ) > 0
  )
}

/** Run `fn`, flagging it as slow if it takes longer than SLOW_MS and the server may be asleep. */
export async function trackSlow<T>(fn: () => Promise<T>): Promise<T> {
  const state = { flagged: false }
  const timer = setTimeout(() => {
    if (Date.now() - lastResponseAt < AWAKE_MS) return
    state.flagged = true
    setSlow(1)
  }, SLOW_MS)
  try {
    const result = await fn()
    lastResponseAt = Date.now()
    return result
  } finally {
    clearTimeout(timer)
    if (state.flagged) setSlow(-1)
  }
}

// --- refresh -------------------------------------------------------------------------------

let refreshing: Promise<boolean> | null = null

/** Exchange the refresh token for a new pair. Concurrent callers share one request. */
export function refreshAccessToken(): Promise<boolean> {
  refreshing ??= (async () => {
    const refreshToken = getRefreshToken()
    if (!refreshToken) return false
    try {
      const res = await fetch(`${API_BASE}/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: refreshToken }),
      })
      if (!res.ok) {
        clearTokens()
        return false
      }
      setTokens((await res.json()) as TokenPair)
      return true
    } catch {
      return false // network error: keep the refresh token, try again later
    } finally {
      refreshing = null
    }
  })()
  return refreshing
}

// --- client ------------------------------------------------------------------------------

const retryCopies = new Map<string, Request>()

const authMiddleware: Middleware = {
  onRequest({ request, id }) {
    const token = getAccessToken()
    if (token) request.headers.set('Authorization', `Bearer ${token}`)
    if (!request.url.includes('/auth/')) retryCopies.set(id, request.clone())
    return request
  },
  async onResponse({ response, id }) {
    const copy = retryCopies.get(id)
    retryCopies.delete(id)
    if (response.status !== 401 || !copy) return response
    if (!(await refreshAccessToken())) {
      clearTokens()
      return response
    }
    copy.headers.set('Authorization', `Bearer ${getAccessToken() ?? ''}`)
    return fetch(copy)
  },
}

export const api = createClient<paths>({
  baseUrl: API_URL, // schema paths already start with /api/v1
  fetch: (request: Request) => trackSlow(() => fetch(request)),
})
api.use(authMiddleware)

// --- errors --------------------------------------------------------------------------------

export class ApiError extends Error {
  readonly status: number

  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}

/** Human-readable message from FastAPI's `{"detail": ...}` error bodies. */
export function errorMessage(error: unknown, status: number): string {
  if (status === 0) return "Can't reach the server. Check your connection."
  if (status === 429) return "You're going a bit fast. Please wait a moment and try again."
  if (status >= 500) return 'Something went wrong on our side. Please try again.'
  const detail = (error as { detail?: unknown } | undefined)?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    const first = detail[0] as { msg?: string; loc?: unknown[] } | undefined
    const field = first?.loc?.at(-1)
    return first?.msg
      ? `${typeof field === 'string' ? `${field}: ` : ''}${first.msg}`
      : 'Invalid input'
  }
  return 'Request failed'
}

/** Unwrap an openapi-fetch result: return data or throw an ApiError with a friendly message. */
export function unwrap<T>(result: { data?: T; error?: unknown; response: Response }): T {
  if (result.error !== undefined || result.data === undefined) {
    throw new ApiError(errorMessage(result.error, result.response.status), result.response.status)
  }
  return result.data
}

// --- shared queries ------------------------------------------------------------------------

/** The signed-in user (name, role, demo flag). Cached; used by the nav and settings. */
export function useMe() {
  return useQuery({
    queryKey: ['me'],
    queryFn: async () => unwrap(await api.GET('/api/v1/users/me')),
    staleTime: 5 * 60_000,
  })
}

/** Send a file as multipart/form-data through the typed client. */
export function formBody(field: string, file: Blob, fileName: string) {
  const form = new FormData()
  form.append(field, file, fileName)
  return {
    body: form as unknown as { file: string },
    bodySerializer: (b: unknown) => b as FormData,
  }
}
