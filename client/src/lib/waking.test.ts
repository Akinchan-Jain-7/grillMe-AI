import { renderHook, act } from '@testing-library/react'

import { trackSlow, useServerWaking } from './api'

const after = (ms: number) => () => new Promise<void>((resolve) => setTimeout(resolve, ms))

it('says the server is waking up only when it has not answered recently', async () => {
  vi.useFakeTimers()
  const { result } = renderHook(() => useServerWaking())

  const first = trackSlow(after(10_000))
  await act(() => vi.advanceTimersByTimeAsync(3000))
  expect(result.current).toBe(true) // cold start
  await act(() => vi.advanceTimersByTimeAsync(7000))
  await first
  expect(result.current).toBe(false)

  const second = trackSlow(after(10_000)) // e.g. the AI is thinking about an answer
  await act(() => vi.advanceTimersByTimeAsync(3000))
  expect(result.current).toBe(false)
  await act(() => vi.advanceTimersByTimeAsync(7000))
  await second
  vi.useRealTimers()
})
