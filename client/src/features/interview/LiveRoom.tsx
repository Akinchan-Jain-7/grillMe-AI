import { useQueryClient } from '@tanstack/react-query'
import { Check, Keyboard, Mic, MicOff, PhoneOff, RotateCcw, SkipForward, Video } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { ConfirmDialog } from '@/components/ui/dialog'
import { ErrorState } from '@/components/ui/feedback'
import { Textarea } from '@/components/ui/input'
import { Timer } from '@/components/ui/timer'
import { api, ApiError, formBody, unwrap, type Schemas } from '@/lib/api'
import { streamEvents } from '@/lib/sse'

import { InterviewerAvatar, type RoomMood } from './InterviewerAvatar'
import { playPcm, readChunks, recordAnswer, speakInBrowser, type Recording } from './liveAudio'

type Stage = 'lobby' | 'thinking' | 'speaking' | 'listening' | 'scoring' | 'error'

/** What the interviewer says next, as sent by the server. */
type Line =
  | { kind: 'question'; spoken: string; isFollowup: boolean; progress: Schemas['Progress'] }
  | { kind: 'closing'; spoken: string }
  | { kind: 'finished' }

/** How the candidate responded to a question. */
type Reply =
  | { kind: 'audio'; recording: Recording }
  | { kind: 'text'; text: string }
  | { kind: 'skip' }
  | { kind: 'repeat' }
  | { kind: 'switch' } // between talking and typing
  | { kind: 'silence' }

const STATUS: Record<Stage, string> = {
  lobby: 'Waiting for you to join',
  thinking: 'Thinking…',
  speaking: 'Speaking',
  listening: 'Listening to you',
  scoring: 'Preparing your report. This can take up to a minute…',
  error: 'Connection problem',
}
const MOOD: Partial<Record<Stage, RoomMood>> = {
  thinking: 'thinking',
  scoring: 'thinking',
  speaking: 'speaking',
  listening: 'listening',
}

/** A function, because TypeScript assumes `signal.aborted` can't change across an `await`. */
const stopped = (signal: AbortSignal) => signal.aborted

async function nextLine(id: string, signal: AbortSignal): Promise<Line> {
  const got: { line: Line | null; failure: string | null } = { line: null, failure: null }
  await streamEvents(
    `/interviews/${id}/stream`,
    (event, data) => {
      if (event === 'question') {
        got.line = {
          kind: 'question',
          spoken: `${String(data.reaction)} ${String(data.question)}`.trim(),
          isFollowup: Boolean(data.is_followup),
          progress: data.progress as Schemas['Progress'],
        }
      }
      if (event === 'closing') got.line = { kind: 'closing', spoken: String(data.text) }
      if (event === 'done' && data.status === 'finished') got.line = { kind: 'finished' }
      if (event === 'error') got.failure = String(data.detail)
    },
    signal,
  )
  if (!got.line) throw new Error(got.failure ?? "Couldn't load the next question.")
  return got.line
}

interface RoomAudio {
  context: AudioContext
  mic: MediaStream | null
}

function closeAudio(audio: RoomAudio | null) {
  audio?.mic?.getTracks().forEach((t) => {
    t.stop()
  })
  void audio?.context.close()
}

/** A spoken interview that runs by itself: the interviewer talks, we listen until the candidate
 *  stops, send the answer, and go round again. Scores appear only in the final report. */
export function LiveRoom({ interview }: { interview: Schemas['InterviewDetail'] }) {
  const id = interview.id
  const path = { params: { path: { interview_id: id } } }
  const navigate = useNavigate()
  const queryClient = useQueryClient()

  const [stage, setStage] = useState<Stage>('lobby')
  const [line, setLine] = useState<Line | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [error, setError] = useState('')
  const [hasMic, setHasMic] = useState(true)
  const [demoVoice, setDemoVoice] = useState(false)
  const [typing, setTyping] = useState(false)
  const [draft, setDraft] = useState('')
  const [joinedAt, setJoinedAt] = useState(0)

  const avatarRef = useRef<HTMLDivElement>(null)
  const meterRef = useRef<HTMLDivElement>(null)
  const audioRef = useRef<RoomAudio | null>(null)
  const loopRef = useRef<AbortController | null>(null)
  const leftRef = useRef(false)
  const replyRef = useRef<((reply: Reply) => void) | null>(null)
  const finishAnswerRef = useRef<(() => void) | null>(null)
  const typingRef = useRef(false) // read by the running conversation; `typing` is for the UI

  // Leaving the page: stop talking, stop the microphone.
  useEffect(() => {
    leftRef.current = false
    return () => {
      leftRef.current = true
      loopRef.current?.abort()
      closeAudio(audioRef.current)
    }
  }, [])

  function showLevel(level: number) {
    const value = String(Math.min(1, level * 5))
    avatarRef.current?.style.setProperty('--level', value)
    meterRef.current?.style.setProperty('--level', value)
  }

  /** Say a line out loud. Returns the AI voice's audio so "Repeat" doesn't generate it again. */
  async function say(
    current: { spoken: string },
    signal: AbortSignal,
    cached: Uint8Array[] | null,
  ) {
    const { context } = audioRef.current ?? {}
    const saved: Uint8Array[] = []
    try {
      let chunks: Iterable<Uint8Array> | AsyncIterable<Uint8Array> | null = cached
      if (!chunks) {
        const { data, response } = await api.GET('/api/v1/interviews/{interview_id}/speech', {
          ...path,
          parseAs: 'stream',
          signal,
        })
        if (response.status === 200 && data) chunks = readChunks(data, saved)
        if (response.status === 204) setDemoVoice(true)
      }
      if (stopped(signal)) return null
      if (chunks && context) {
        setStage('speaking')
        await playPcm(context, chunks, showLevel, signal)
        return cached ?? saved
      }
    } catch {
      // No AI voice right now: the browser's voice below keeps the interview going.
    }
    if (stopped(signal)) return null
    setStage('speaking')
    const wobble = setInterval(() => {
      showLevel(0.04 + Math.random() * 0.12)
    }, 120)
    await speakInBrowser(current.spoken, signal)
    clearInterval(wobble)
    showLevel(0)
    return null
  }

  function listen(signal: AbortSignal): Promise<Reply> {
    setStage('listening')
    const round = new AbortController() // ends this recording when another reply wins
    const stopRound = () => {
      round.abort()
    }
    signal.addEventListener('abort', stopRound)
    return new Promise<Reply>((resolve) => {
      const settle = (reply: Reply) => {
        replyRef.current = null
        finishAnswerRef.current = null
        signal.removeEventListener('abort', stopRound)
        round.abort()
        resolve(reply)
      }
      replyRef.current = settle
      const { context, mic } = audioRef.current ?? {}
      if (!context || !mic || typingRef.current) return // don't record keyboard noise
      const recording = recordAnswer(context, mic, showLevel, round.signal)
      finishAnswerRef.current = recording.finish
      void recording.result.then((r) => {
        if (round.signal.aborted && !signal.aborted) return // answered another way
        settle(r ? { kind: 'audio', recording: r } : { kind: 'silence' })
      })
    })
  }

  async function send(reply: Reply) {
    if (reply.kind === 'skip') {
      unwrap(await api.POST('/api/v1/interviews/{interview_id}/skip', path))
    } else if (reply.kind === 'text') {
      const body = { text: reply.text }
      unwrap(await api.POST('/api/v1/interviews/{interview_id}/answer', { ...path, body }))
    } else if (reply.kind === 'audio') {
      const { audio, fileName } = reply.recording
      unwrap(
        await api.POST('/api/v1/interviews/{interview_id}/answer-audio', {
          ...path,
          ...formBody('file', audio, fileName),
        }),
      )
    }
  }

  /** Ask one question and stay on it until an answer has been accepted. */
  async function askAndListen(current: { spoken: string }, signal: AbortSignal) {
    let audio = await say(current, signal, null)
    while (!stopped(signal)) {
      const reply = await listen(signal)
      if (stopped(signal)) return
      setNotice(null)
      if (reply.kind === 'switch') continue
      if (reply.kind === 'repeat') {
        audio = await say(current, signal, audio)
        continue
      }
      if (reply.kind === 'silence') {
        setNotice("Take your time. I can't hear you yet, so check your microphone or type instead.")
        continue
      }
      setStage('thinking')
      try {
        await send(reply)
        setDraft('')
        return
      } catch (e) {
        // 422: the recording had no words in it. Just listen again.
        if (!(e instanceof ApiError) || e.status !== 422) throw e
        setNotice("Sorry, I didn't catch that. Could you say it again?")
      }
    }
  }

  async function finish() {
    setStage('scoring')
    unwrap(await api.POST('/api/v1/interviews/{interview_id}/finish', path))
    void queryClient.invalidateQueries({ queryKey: ['interviews'] })
    void queryClient.invalidateQueries({ queryKey: ['interview', id] })
    void navigate(`/app/report/${id}`, { replace: true })
  }

  /** Run the conversation from wherever the server says it is (also after a retry). */
  async function converse() {
    loopRef.current?.abort()
    const controller = new AbortController()
    loopRef.current = controller
    const { signal } = controller
    try {
      while (!stopped(signal)) {
        setStage('thinking')
        const next = await nextLine(id, signal)
        if (stopped(signal)) return
        setLine(next)
        if (next.kind === 'question') {
          await askAndListen(next, signal)
          continue
        }
        if (next.kind === 'closing') await say(next, signal, null)
        if (!stopped(signal)) await finish()
        return
      }
    } catch (e) {
      if (stopped(signal)) return
      setError((e as Error).message)
      setStage('error')
    }
  }

  async function endEarly() {
    loopRef.current?.abort()
    try {
      await finish()
    } catch (e) {
      setError((e as Error).message)
      setStage('error')
    }
  }

  function switchTyping(on: boolean) {
    typingRef.current = on
    setTyping(on)
    replyRef.current?.({ kind: 'switch' })
  }

  /** Runs on the Join click: browsers only allow sound and the microphone after one. */
  async function join() {
    setStage('thinking') // hides the Join button, so it can't be clicked twice
    setJoinedAt(Date.now())
    const context = new AudioContext()
    void context.resume()
    let mic: MediaStream | null = null
    try {
      if (typeof MediaRecorder === 'undefined') throw new Error('recording not supported')
      mic = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true },
      })
    } catch {
      setHasMic(false)
      switchTyping(true)
    }
    if (leftRef.current) {
      closeAudio({ context, mic }) // left while the browser was still asking for the microphone
      return
    }
    audioRef.current = { context, mic }
    await converse()
  }

  const question = line?.kind === 'question' ? line : null
  const spoken = line && line.kind !== 'finished' ? line.spoken : null
  const listening = stage === 'listening'

  return (
    <div className="mx-auto flex max-w-4xl flex-col gap-4">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">{interview.role}</h1>
          <p className="text-muted-foreground text-sm">
            Live interview
            {question
              ? ` · Question ${String(question.progress.question_number)} of ${String(question.progress.total_questions)}`
              : ''}
          </p>
        </div>
        {stage === 'lobby' || stage === 'scoring' ? null : (
          <div className="flex items-center gap-3">
            <Timer startedAt={joinedAt} softLimit={Infinity} label="Interview time" />
            <ConfirmDialog
              trigger={
                <Button variant="danger" size="sm">
                  <PhoneOff className="size-4" aria-hidden /> End interview
                </Button>
              }
              title="End the interview now?"
              description="You'll get a report on the questions you've answered so far."
              confirmLabel="End and see report"
              onConfirm={() => void endEarly()}
            />
          </div>
        )}
      </header>

      <Card className="relative flex min-h-96 flex-col items-center justify-center gap-5 p-6">
        <InterviewerAvatar mood={MOOD[stage] ?? 'waiting'} ref={avatarRef} />
        <div className="flex items-center gap-2">
          <Badge tone="accent">AI interviewer</Badge>
          {question?.isFollowup ? <Badge tone="ok">Follow-up</Badge> : null}
        </div>
        <p role="status" className="text-muted-foreground text-center text-sm">
          {STATUS[stage]}
        </p>
        {stage === 'lobby' ? (
          <div className="flex max-w-md flex-col items-center gap-3 text-center">
            <p className="text-sm">
              Your interviewer will talk to you. Answer out loud like a real interview: pause for
              three seconds when you&apos;re done and they&apos;ll carry on. Headphones help.
            </p>
            <Button size="lg" onClick={() => void join()}>
              <Video className="size-5" aria-hidden /> Join interview
            </Button>
            <p className="text-muted-foreground text-xs">
              Your browser will ask for the microphone. Recordings are never stored.
            </p>
          </div>
        ) : null}
        {spoken && stage !== 'error' && stage !== 'scoring' ? (
          <p className="max-w-2xl text-center text-lg leading-relaxed">{spoken}</p>
        ) : null}
        {stage === 'error' ? <ErrorState message={error} onRetry={() => void converse()} /> : null}
      </Card>

      {notice && listening ? (
        <p role="alert" className="bg-accent-soft text-accent rounded-lg p-3 text-sm">
          {notice}
        </p>
      ) : null}

      {listening ? (
        <Card className="flex flex-col gap-3 p-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              {hasMic ? (
                <>
                  <Mic className="text-success size-5" aria-hidden />
                  <div
                    ref={meterRef}
                    className="bg-muted h-2 w-28 overflow-hidden rounded-full"
                    aria-hidden
                  >
                    <div
                      className="bg-success h-full origin-left"
                      style={{ transform: 'scaleX(var(--level, 0))' }}
                    />
                  </div>
                  <span className="text-sm">{typing ? 'Microphone paused' : 'Your turn'}</span>
                </>
              ) : (
                <>
                  <MicOff className="text-muted-foreground size-5" aria-hidden />
                  <span className="text-sm">No microphone, so type your answers.</span>
                </>
              )}
            </div>
            <div className="flex flex-wrap gap-2">
              <Button
                variant="ghost"
                size="sm"
                onClick={() => {
                  replyRef.current?.({ kind: 'repeat' })
                }}
              >
                <RotateCcw className="size-4" aria-hidden /> Repeat
              </Button>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => {
                  replyRef.current?.({ kind: 'skip' })
                }}
              >
                <SkipForward className="size-4" aria-hidden /> Skip
              </Button>
              {hasMic ? (
                <>
                  <Button
                    variant="ghost"
                    size="sm"
                    aria-pressed={typing}
                    onClick={() => {
                      switchTyping(!typing)
                    }}
                  >
                    <Keyboard className="size-4" aria-hidden /> Type
                  </Button>
                  <Button
                    size="sm"
                    disabled={typing}
                    onClick={() => {
                      finishAnswerRef.current?.()
                    }}
                  >
                    <Check className="size-4" aria-hidden /> I&apos;m done
                  </Button>
                </>
              ) : null}
            </div>
          </div>
          {typing ? (
            <div className="flex flex-col gap-2">
              <label htmlFor="live-answer" className="text-sm font-medium">
                Your answer
              </label>
              <Textarea
                id="live-answer"
                value={draft}
                maxLength={6000}
                onChange={(e) => {
                  setDraft(e.target.value)
                }}
              />
              <Button
                size="sm"
                className="self-end"
                disabled={!draft.trim()}
                onClick={() => {
                  replyRef.current?.({ kind: 'text', text: draft })
                }}
              >
                Send answer
              </Button>
            </div>
          ) : null}
        </Card>
      ) : null}

      {demoVoice && stage !== 'scoring' ? (
        <p className="text-muted-foreground text-center text-xs">
          Demo AI is on: the interviewer uses your browser&apos;s voice and can&apos;t understand
          what you say. Set LLM_PROVIDER=openai on the server for the real interviewer.
        </p>
      ) : null}
    </div>
  )
}
