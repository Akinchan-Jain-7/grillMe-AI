/**
 * Audio for the live interview room: play the interviewer's lines and record spoken answers,
 * noticing by itself when the candidate has finished talking. No React in here.
 */

export const SPEECH_LEVEL = 0.02 // loudness (RMS, 0..1) above which we count it as talking
export const END_SILENCE_MS = 3000 // pause that ends an answer (people do stop to think)
export const NO_SPEECH_MS = 20_000 // never started talking
export const MAX_ANSWER_MS = 120_000 // same 2-minute cap as the text interview's recorder

export type TurnState = 'listening' | 'finished' | 'no-speech'

/** Decides when an answer is over, from a series of loudness readings. Pure, so it's testable. */
export function createTurnDetector(startedAt: number) {
  let lastSpeechAt: number | null = null
  return (level: number, now: number): TurnState => {
    if (level >= SPEECH_LEVEL) lastSpeechAt = now
    if (lastSpeechAt === null) return now - startedAt >= NO_SPEECH_MS ? 'no-speech' : 'listening'
    if (now - lastSpeechAt >= END_SILENCE_MS || now - startedAt >= MAX_ANSWER_MS) return 'finished'
    return 'listening'
  }
}

export function loudness(samples: Float32Array): number {
  let sum = 0
  for (const s of samples) sum += s * s
  return Math.sqrt(sum / Math.max(1, samples.length))
}

/** Call `onLevel` with the loudness of `node` about 20 times a second until stopped. */
function meter(context: AudioContext, node: AudioNode, onLevel: (level: number) => void) {
  const analyser = context.createAnalyser()
  analyser.fftSize = 1024
  node.connect(analyser)
  const samples = new Float32Array(analyser.fftSize)
  const timer = setInterval(() => {
    analyser.getFloatTimeDomainData(samples)
    onLevel(loudness(samples))
  }, 50)
  return () => {
    clearInterval(timer)
    node.disconnect(analyser)
    onLevel(0)
  }
}

/** Joins network chunks into whole 16-bit samples: a chunk can end in the middle of one. */
export function createPcmDecoder() {
  let odd: number | null = null
  return (chunk: Uint8Array): Float32Array<ArrayBuffer> => {
    const bytes = new Uint8Array((odd === null ? 0 : 1) + chunk.length)
    if (odd !== null) bytes[0] = odd
    bytes.set(chunk, bytes.length - chunk.length)
    odd = bytes.length % 2 ? (bytes.at(-1) ?? null) : null
    const view = new DataView(bytes.buffer)
    const samples = new Float32Array(Math.floor(bytes.length / 2))
    for (let i = 0; i < samples.length; i++) samples[i] = view.getInt16(i * 2, true) / 32768
    return samples
  }
}

/** Play raw PCM (24 kHz, 16-bit, mono) while it is still arriving. Resolves when the last chunk
 *  has been heard or `signal` aborts. */
export async function playPcm(
  context: AudioContext,
  chunks: Iterable<Uint8Array> | AsyncIterable<Uint8Array>,
  onLevel: (level: number) => void,
  signal: AbortSignal,
): Promise<void> {
  const output = context.createGain()
  output.connect(context.destination)
  const stopMeter = meter(context, output, onLevel)
  const decode = createPcmDecoder()
  let playUntil = context.currentTime + 0.15 // small head start, so network jitter isn't heard
  try {
    for await (const chunk of chunks) {
      if (signal.aborted) return
      const samples = decode(chunk)
      if (!samples.length) continue
      const buffer = context.createBuffer(1, samples.length, 24_000)
      buffer.copyToChannel(samples, 0)
      const source = context.createBufferSource()
      source.buffer = buffer
      source.connect(output)
      playUntil = Math.max(playUntil, context.currentTime + 0.02)
      source.start(playUntil)
      playUntil += buffer.duration
    }
    await new Promise<void>((resolve) => {
      const timer = setTimeout(resolve, Math.max(0, playUntil - context.currentTime) * 1000)
      signal.addEventListener('abort', () => {
        clearTimeout(timer)
        resolve()
      })
      if (signal.aborted) resolve()
    })
  } finally {
    stopMeter()
    output.disconnect()
  }
}

/** Read a response body chunk by chunk, keeping a copy in `saved` (for "Repeat"). */
export async function* readChunks(body: ReadableStream<Uint8Array>, saved: Uint8Array[]) {
  const reader = body.getReader()
  for (;;) {
    const { done, value } = await reader.read()
    if (done) return
    saved.push(value)
    yield value
  }
}

/** Speak with the browser's built-in voice (free, offline). Resolves even if the browser has
 *  no voices or never reports the end, so the interview can't get stuck. */
export function speakInBrowser(text: string, signal: AbortSignal): Promise<void> {
  if (!('speechSynthesis' in window) || signal.aborted) return Promise.resolve()
  const synth = window.speechSynthesis
  return new Promise<void>((resolve) => {
    const finish = () => {
      clearTimeout(timer)
      signal.removeEventListener('abort', cancel)
      resolve()
    }
    const cancel = () => {
      synth.cancel()
      finish()
    }
    const timer = setTimeout(cancel, 3000 + text.split(/\s+/).length * 600)
    const utterance = new SpeechSynthesisUtterance(text)
    utterance.lang = 'en-US'
    utterance.onend = finish
    utterance.onerror = finish
    signal.addEventListener('abort', cancel)
    synth.cancel()
    synth.speak(utterance)
  })
}

export interface Recording {
  audio: Blob
  fileName: string
}

/** Record one answer. Resolves with the audio once the candidate stops talking (or `finish` is
 *  called), or null if they never spoke or `signal` aborted. */
export function recordAnswer(
  context: AudioContext,
  stream: MediaStream,
  onLevel: (level: number) => void,
  signal: AbortSignal,
): { finish: () => void; result: Promise<Recording | null> } {
  const recorder = new MediaRecorder(stream)
  const chunks: Blob[] = []
  let keep = true
  const stop = (keepAudio: boolean) => {
    if (recorder.state === 'inactive') return
    keep = keepAudio
    recorder.stop()
  }
  const abort = () => {
    stop(false)
  }
  const result = new Promise<Recording | null>((resolve) => {
    const detect = createTurnDetector(performance.now())
    const microphone = context.createMediaStreamSource(stream)
    const stopMeter = meter(context, microphone, (level) => {
      onLevel(level)
      const state = detect(level, performance.now())
      if (state === 'finished') stop(true)
      if (state === 'no-speech') stop(false)
    })
    recorder.ondataavailable = (e) => {
      if (e.data.size > 0) chunks.push(e.data)
    }
    recorder.onstop = () => {
      stopMeter()
      signal.removeEventListener('abort', abort)
      const type = recorder.mimeType || 'audio/webm'
      const ext = type.includes('mp4') ? 'm4a' : type.includes('ogg') ? 'ogg' : 'webm'
      resolve(
        keep && chunks.length
          ? { audio: new Blob(chunks, { type }), fileName: `answer.${ext}` }
          : null,
      )
    }
    signal.addEventListener('abort', abort)
    recorder.start()
    if (signal.aborted) abort()
  })
  return {
    finish: () => {
      stop(true)
    },
    result,
  }
}
