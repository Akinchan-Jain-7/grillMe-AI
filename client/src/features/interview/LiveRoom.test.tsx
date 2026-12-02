import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'

import type { Schemas } from '@/lib/api'

import { LiveRoom } from './LiveRoom'

const interview: Schemas['InterviewDetail'] = {
  id: 'i1',
  type: 'technical',
  role: 'Software Engineer',
  difficulty: 'medium',
  num_questions: 2,
  status: 'active',
  resume_id: null,
  jd_id: null,
  overall_score: null,
  created_at: '2026-12-02T00:00:00Z',
  finished_at: null,
  progress: {
    phase: 'ask_ready',
    question_number: 1,
    total_questions: 2,
    is_followup: false,
    live: true,
  },
  turns: [],
}

afterEach(() => {
  vi.unstubAllGlobals()
})

it('turns the microphone off if you leave before allowing it, and joins only once', async () => {
  const stop = vi.fn()
  const close = vi.fn().mockResolvedValue(undefined)
  let allow: (stream: unknown) => void = () => undefined
  const getUserMedia = vi.fn(
    () =>
      new Promise((resolve) => {
        allow = resolve
      }),
  )
  const fetchMock = vi.fn()
  vi.stubGlobal('fetch', fetchMock)
  vi.stubGlobal('MediaRecorder', vi.fn())
  vi.stubGlobal(
    'AudioContext',
    vi.fn(function () {
      return { resume: vi.fn().mockResolvedValue(undefined), close }
    }),
  )
  Object.defineProperty(navigator, 'mediaDevices', { value: { getUserMedia }, configurable: true })

  const { unmount } = render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <LiveRoom interview={interview} />
      </MemoryRouter>
    </QueryClientProvider>,
  )
  await userEvent.click(screen.getByRole('button', { name: 'Join interview' }))
  expect(screen.queryByRole('button', { name: 'Join interview' })).not.toBeInTheDocument()
  expect(getUserMedia).toHaveBeenCalledTimes(1)

  unmount()
  await act(async () => {
    allow({ getTracks: () => [{ stop }] })
    await Promise.resolve()
  })
  expect(stop).toHaveBeenCalled()
  expect(close).toHaveBeenCalled()
  expect(fetchMock).not.toHaveBeenCalled() // the conversation never starts
})
