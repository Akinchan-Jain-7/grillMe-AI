import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { toast } from 'sonner'

import { VoiceRecorder } from './VoiceRecorder'

vi.mock('sonner', () => ({ toast: { error: vi.fn(), success: vi.fn() } }))

describe('VoiceRecorder', () => {
  it('explains when the browser cannot record (jsdom has no MediaRecorder)', async () => {
    const onRecorded = vi.fn()
    render(<VoiceRecorder onRecorded={onRecorded} />)
    await userEvent.click(screen.getByRole('button', { name: /answer by voice/i }))
    expect(toast.error).toHaveBeenCalledWith(expect.stringMatching(/can't record audio/))
    expect(onRecorded).not.toHaveBeenCalled()
  })

  it('can be disabled while an answer is being sent', () => {
    render(<VoiceRecorder onRecorded={vi.fn()} disabled />)
    expect(screen.getByRole('button', { name: /answer by voice/i })).toBeDisabled()
  })
})
