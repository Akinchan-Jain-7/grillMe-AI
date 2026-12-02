import {
  createPcmDecoder,
  createTurnDetector,
  END_SILENCE_MS,
  loudness,
  MAX_ANSWER_MS,
  NO_SPEECH_MS,
  speakInBrowser,
  SPEECH_LEVEL,
} from './liveAudio'

const LOUD = SPEECH_LEVEL * 3
const QUIET = SPEECH_LEVEL / 3

describe('createTurnDetector', () => {
  it('ends an answer after a long pause, not during a short one', () => {
    const detect = createTurnDetector(0)
    expect(detect(LOUD, 1000)).toBe('listening')
    expect(detect(QUIET, 1000 + END_SILENCE_MS - 1)).toBe('listening')
    expect(detect(LOUD, 1000 + END_SILENCE_MS)).toBe('listening') // carried on talking
    expect(detect(QUIET, 1000 + 2 * END_SILENCE_MS)).toBe('finished')
  })

  it('allows thinking time before the first word, then reports no speech', () => {
    const detect = createTurnDetector(0)
    expect(detect(QUIET, END_SILENCE_MS * 2)).toBe('listening')
    expect(detect(QUIET, NO_SPEECH_MS)).toBe('no-speech')
  })

  it('stops at the two-minute cap even if the candidate never pauses', () => {
    const detect = createTurnDetector(0)
    expect(detect(LOUD, MAX_ANSWER_MS - 1)).toBe('listening')
    expect(detect(LOUD, MAX_ANSWER_MS)).toBe('finished')
  })
})

it('decodes 16-bit audio even when a chunk ends in the middle of a sample', () => {
  const decode = createPcmDecoder()
  // samples 16384 (00 40) and -32768 (00 80), split after three bytes
  expect([...decode(new Uint8Array([0x00, 0x40, 0x00]))]).toEqual([0.5])
  expect([...decode(new Uint8Array([0x80]))]).toEqual([-1])
})

it('measures loudness as the root mean square', () => {
  expect(loudness(new Float32Array([0, 0]))).toBe(0)
  expect(loudness(new Float32Array([0.5, -0.5]))).toBeCloseTo(0.5)
})

describe('speakInBrowser', () => {
  afterEach(() => {
    vi.useRealTimers()
    vi.unstubAllGlobals()
  })

  it('does nothing without browser speech support', async () => {
    await expect(speakInBrowser('hi', new AbortController().signal)).resolves.toBeUndefined()
  })

  it('moves on if the browser never says it finished', async () => {
    vi.useFakeTimers()
    const cancel = vi.fn()
    vi.stubGlobal('speechSynthesis', { cancel, speak: vi.fn() })
    vi.stubGlobal('SpeechSynthesisUtterance', vi.fn())
    const done = vi.fn()
    void speakInBrowser('two words', new AbortController().signal).then(done)
    await vi.advanceTimersByTimeAsync(1000)
    expect(done).not.toHaveBeenCalled()
    await vi.advanceTimersByTimeAsync(5000)
    expect(done).toHaveBeenCalled()
  })
})
