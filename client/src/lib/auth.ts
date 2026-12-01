/**
 * Token storage.
 * - Access token: memory only (gone on reload; a refresh brings it back).
 * - Refresh token: localStorage, rotated on every refresh; the server revokes all sessions if
 *   an old one is ever reused. Trade-off vs an httpOnly cookie is in docs/decisions.md (D16).
 */
import { useSyncExternalStore } from 'react'

const REFRESH_KEY = 'grillme.refresh'

let accessToken: string | null = null
let version = 0
const listeners = new Set<() => void>()

function emit(): void {
  version += 1
  listeners.forEach((listener) => {
    listener()
  })
}

export interface TokenPair {
  access_token: string
  refresh_token: string
}

export function getAccessToken(): string | null {
  return accessToken
}

export function getRefreshToken(): string | null {
  try {
    return localStorage.getItem(REFRESH_KEY)
  } catch {
    return null
  }
}

export function setTokens(tokens: TokenPair): void {
  accessToken = tokens.access_token
  try {
    localStorage.setItem(REFRESH_KEY, tokens.refresh_token)
  } catch {
    // storage blocked (private mode): the session lasts until the tab closes
  }
  emit()
}

export function clearTokens(): void {
  accessToken = null
  try {
    localStorage.removeItem(REFRESH_KEY)
  } catch {
    // ignore
  }
  emit()
}

/** True when we hold a refresh token (we may still need to refresh the access token). */
export function hasSession(): boolean {
  return accessToken !== null || getRefreshToken() !== null
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

/** Re-renders when the user logs in or out. */
export function useIsAuthenticated(): boolean {
  useSyncExternalStore(subscribe, () => version)
  return hasSession()
}
