/**
 * Read a Server-Sent Events stream with fetch (EventSource can't send an Authorization header).
 * Calls `onEvent(event, data)` for each `event:` / `data:` block; refreshes the token once on 401.
 */
import { API_BASE, refreshAccessToken } from './api'
import { getAccessToken } from './auth'

export type SseHandler = (event: string, data: Record<string, unknown>) => void

export function parseBlock(block: string): { event: string; data: Record<string, unknown> } | null {
  let event = 'message'
  let data = ''
  for (const line of block.split('\n')) {
    if (line.startsWith('event:')) event = line.slice(6).trim()
    else if (line.startsWith('data:')) data += line.slice(5).trim()
  }
  if (!data) return null
  try {
    return { event, data: JSON.parse(data) as Record<string, unknown> }
  } catch {
    return null
  }
}

export async function streamEvents(
  path: string,
  onEvent: SseHandler,
  signal?: AbortSignal,
  retried = false,
): Promise<void> {
  const token = getAccessToken()
  const response = await fetch(`${API_BASE}${path}`, {
    headers: {
      Accept: 'text/event-stream',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    signal,
  })
  if (response.status === 401 && !retried && (await refreshAccessToken())) {
    return streamEvents(path, onEvent, signal, true)
  }
  if (!response.ok || !response.body) {
    onEvent('error', { detail: `Could not load the question (HTTP ${response.status}).` })
    return
  }
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  for (;;) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, '\n')
    let end = buffer.indexOf('\n\n')
    while (end !== -1) {
      const parsed = parseBlock(buffer.slice(0, end))
      buffer = buffer.slice(end + 2)
      if (parsed) onEvent(parsed.event, parsed.data)
      end = buffer.indexOf('\n\n')
    }
  }
}
