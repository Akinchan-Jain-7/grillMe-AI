import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Flag, Lightbulb, SkipForward, Volume2, VolumeX } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import { Navigate, useNavigate, useParams } from 'react-router'
import { toast } from 'sonner'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { ConfirmDialog } from '@/components/ui/dialog'
import { ErrorState, PageSpinner } from '@/components/ui/feedback'
import { Textarea } from '@/components/ui/input'
import { ScoreRing } from '@/components/ui/score-ring'
import { Timer } from '@/components/ui/timer'
import { api, formBody, unwrap, type Schemas } from '@/lib/api'
import { bulletsToMarkdown } from '@/lib/format'
import { streamEvents } from '@/lib/sse'

import { LiveRoom } from './LiveRoom'
import { VoiceRecorder } from './VoiceRecorder'

interface LiveQuestion {
  turnId: string
  text: string
  isFollowup: boolean
  number: number
  total: number
}

type Stage = 'loading' | 'asking' | 'answering' | 'feedback' | 'finished' | 'error'

function speak(text: string) {
  if (!('speechSynthesis' in window)) return
  window.speechSynthesis.cancel()
  window.speechSynthesis.speak(new SpeechSynthesisUtterance(text))
}

function useInterview(id: string) {
  return useQuery({
    queryKey: ['interview', id],
    queryFn: async () =>
      unwrap(
        await api.GET('/api/v1/interviews/{interview_id}', {
          params: { path: { interview_id: id } },
        }),
      ),
  })
}

/** Opens the spoken room or the text interview, depending on how it was set up. */
export default function InterviewPage() {
  const { id = '' } = useParams()
  const detail = useInterview(id)
  if (!detail.data?.progress.live) return <TextInterview id={id} />
  if (detail.data.status !== 'active') return <Navigate to={`/app/report/${id}`} replace />
  return <LiveRoom key={id} interview={detail.data} />
}

function TextInterview({ id }: { id: string }) {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const detail = useInterview(id)

  const [stage, setStage] = useState<Stage>('loading')
  const [streamText, setStreamText] = useState('')
  const [question, setQuestion] = useState<LiveQuestion | null>(null)
  const [answer, setAnswer] = useState('')
  const [hint, setHint] = useState<string | null>(null)
  const [result, setResult] = useState<Schemas['AnswerOut'] | null>(null)
  const [streamError, setStreamError] = useState<string | null>(null)
  const [startedAt, setStartedAt] = useState(() => Date.now())
  const [readAloud, setReadAloud] = useState(false)
  const abortRef = useRef<AbortController | null>(null)

  const ask = useCallback(() => {
    abortRef.current?.abort()
    const controller = new AbortController()
    abortRef.current = controller
    setStage('asking')
    setStreamText('')
    setHint(null)
    setResult(null)
    setStreamError(null)
    void streamEvents(
      `/interviews/${id}/stream`,
      (event, data) => {
        if (event === 'token') setStreamText((t) => t + String(data.text))
        if (event === 'question') {
          const progress = data.progress as Schemas['Progress']
          setQuestion({
            turnId: String(data.turn_id),
            text: String(data.question),
            isFollowup: Boolean(data.is_followup),
            number: progress.question_number,
            total: progress.total_questions,
          })
          setStartedAt(Date.now())
          setStage('answering')
        }
        if (event === 'done' && data.status === 'finished') setStage('finished')
        if (event === 'error') {
          setStreamError(String(data.detail))
          setStage('error')
        }
      },
      controller.signal,
    ).catch((e: unknown) => {
      if ((e as Error).name !== 'AbortError') {
        setStreamError("Couldn't load the next question.")
        setStage('error')
      }
    })
  }, [id])

  // Start (or resume) when the interview loads.
  useEffect(() => {
    if (!detail.data || detail.data.progress.live || stage !== 'loading') return
    if (detail.data.status !== 'active') {
      void navigate(`/app/report/${id}`, { replace: true })
      return
    }
    // Opening the question stream is synchronising with an external system (the server).
    // eslint-disable-next-line react-hooks/set-state-in-effect
    ask()
  }, [detail.data, stage, ask, id, navigate])

  useEffect(() => () => abortRef.current?.abort(), [])

  useEffect(() => {
    if (readAloud && stage === 'answering' && question) speak(question.text)
  }, [readAloud, stage, question])

  const submit = useMutation({
    mutationFn: async (skip: boolean) => {
      const path = { params: { path: { interview_id: id } } }
      return skip
        ? unwrap(await api.POST('/api/v1/interviews/{interview_id}/skip', path))
        : unwrap(
            await api.POST('/api/v1/interviews/{interview_id}/answer', {
              ...path,
              body: { text: answer },
            }),
          )
    },
    onSuccess: (res) => {
      setResult(res)
      setAnswer('')
      setStage('feedback')
      void queryClient.invalidateQueries({ queryKey: ['interview', id] })
    },
    onError: (e) => toast.error(e.message),
  })

  const voice = useMutation({
    mutationFn: async ({ audio, fileName }: { audio: Blob; fileName: string }) =>
      unwrap(
        await api.POST('/api/v1/interviews/{interview_id}/answer-audio', {
          params: { path: { interview_id: id } },
          ...formBody('file', audio, fileName),
        }),
      ),
    onSuccess: (res) => {
      setResult(res)
      setAnswer('')
      setStage('feedback')
      if (res.transcript) toast.success('Got it. We transcribed your answer.')
      void queryClient.invalidateQueries({ queryKey: ['interview', id] })
    },
    onError: (e) => toast.error(e.message),
  })

  const getHint = useMutation({
    mutationFn: async () =>
      unwrap(
        await api.POST('/api/v1/interviews/{interview_id}/hint', {
          params: { path: { interview_id: id } },
        }),
      ),
    onSuccess: (res) => {
      setHint(res.hint)
    },
    onError: (e) => toast.error(e.message),
  })

  const finish = useMutation({
    mutationFn: async () =>
      unwrap(
        await api.POST('/api/v1/interviews/{interview_id}/finish', {
          params: { path: { interview_id: id } },
        }),
      ),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['interviews'] })
      void navigate(`/app/report/${id}`)
    },
    onError: (e) => toast.error(e.message),
  })

  if (detail.isPending) return <PageSpinner label="Loading your interview…" />
  if (detail.isError)
    return <ErrorState message={detail.error.message} onRetry={() => void detail.refetch()} />

  const previous = detail.data.turns.filter((t) => t.scores !== null)
  const finishedNow = result?.status === 'finished' || stage === 'finished'

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-6">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">{detail.data.role}</h1>
          <p className="text-muted-foreground text-sm">
            {question
              ? `Question ${String(question.number)} of ${String(question.total)}`
              : 'Getting ready…'}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button
            variant="ghost"
            size="icon"
            aria-pressed={readAloud}
            aria-label={readAloud ? 'Stop reading questions aloud' : 'Read questions aloud'}
            onClick={() => {
              setReadAloud(!readAloud)
              if (readAloud) window.speechSynthesis.cancel()
            }}
          >
            {readAloud ? <Volume2 className="size-4" /> : <VolumeX className="size-4" />}
          </Button>
          <ConfirmDialog
            trigger={
              <Button variant="secondary" size="sm">
                <Flag className="size-4" aria-hidden /> End interview
              </Button>
            }
            title="End the interview now?"
            description="You'll get a report on the questions you've answered so far."
            confirmLabel="End and see report"
            onConfirm={() => {
              finish.mutate()
            }}
          />
        </div>
      </header>

      {question ? (
        <div
          className="bg-muted h-1.5 overflow-hidden rounded-full"
          role="progressbar"
          aria-valuemin={0}
          aria-valuemax={question.total}
          aria-valuenow={question.number}
          aria-label="Interview progress"
        >
          <div
            className="bg-accent h-full transition-all"
            style={{ width: `${String((question.number / Math.max(1, question.total)) * 100)}%` }}
          />
        </div>
      ) : null}

      {previous.length > 0 ? (
        <details className="border-border rounded-xl border p-4 text-sm">
          <summary className="cursor-pointer font-medium">
            Earlier in this interview ({previous.length})
          </summary>
          <ol className="mt-3 flex flex-col gap-3">
            {previous.map((t) => (
              <li key={t.id} className="flex flex-col gap-1">
                <p className="font-medium">{t.question}</p>
                <p className="text-muted-foreground">{t.skipped ? 'Skipped' : t.answer_text}</p>
              </li>
            ))}
          </ol>
        </details>
      ) : null}

      <Card className="p-5" aria-live="polite">
        <div className="mb-3 flex items-center gap-2">
          <Badge tone="accent">Interviewer</Badge>
          {question?.isFollowup && stage !== 'asking' ? <Badge tone="ok">Follow-up</Badge> : null}
          {stage === 'answering' ? (
            <span className="ml-auto">
              <Timer startedAt={startedAt} />
            </span>
          ) : null}
        </div>
        {stage === 'asking' ? (
          <p className="text-lg leading-relaxed">
            {streamText || <span className="text-muted-foreground">Thinking of a good one…</span>}
            <span className="bg-accent ml-0.5 inline-block h-5 w-0.5 animate-pulse align-middle" />
          </p>
        ) : stage === 'error' ? (
          <ErrorState message={streamError ?? 'Something went wrong.'} onRetry={ask} />
        ) : question ? (
          <p className="text-lg leading-relaxed">{question.text}</p>
        ) : (
          <p className="text-muted-foreground">Loading…</p>
        )}
      </Card>

      {stage === 'answering' ? (
        <Card className="flex flex-col gap-3 p-5">
          <label htmlFor="answer" className="text-sm font-medium">
            Your answer
          </label>
          <Textarea
            id="answer"
            className="min-h-40"
            value={answer}
            maxLength={6000}
            placeholder="Think out loud: what it is, how it works, trade-offs, an example…"
            onChange={(e) => {
              setAnswer(e.target.value)
            }}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && (e.ctrlKey || e.metaKey) && answer.trim())
                submit.mutate(false)
            }}
          />
          {hint ? (
            <p className="bg-accent-soft text-accent rounded-lg p-3 text-sm" role="note">
              {hint}
            </p>
          ) : null}
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap gap-2">
              <VoiceRecorder
                disabled={submit.isPending || voice.isPending}
                onRecorded={(audio, fileName) => {
                  voice.mutate({ audio, fileName })
                }}
              />
              <Button
                variant="ghost"
                size="sm"
                disabled={hint !== null}
                loading={getHint.isPending}
                onClick={() => {
                  getHint.mutate()
                }}
              >
                <Lightbulb className="size-4" aria-hidden /> Hint (−1)
              </Button>
              <Button
                variant="ghost"
                size="sm"
                disabled={submit.isPending}
                onClick={() => {
                  submit.mutate(true)
                }}
              >
                <SkipForward className="size-4" aria-hidden /> Skip
              </Button>
            </div>
            <Button
              disabled={!answer.trim()}
              loading={submit.isPending}
              onClick={() => {
                submit.mutate(false)
              }}
            >
              Submit answer
            </Button>
          </div>
          <p className="text-muted-foreground text-xs">Tip: Ctrl + Enter submits.</p>
        </Card>
      ) : null}

      {stage === 'feedback' && result?.evaluation ? (
        <FeedbackCard
          result={result.evaluation}
          finished={finishedNow}
          onNext={ask}
          onReport={() => void navigate(`/app/report/${id}`)}
        />
      ) : null}

      {stage === 'finished' && !result ? (
        <Button onClick={() => void navigate(`/app/report/${id}`)}>See your report</Button>
      ) : null}
    </div>
  )
}

function FeedbackCard({
  result,
  finished,
  onNext,
  onReport,
}: {
  result: Schemas['EvaluationOut']
  finished: boolean
  onNext: () => void
  onReport: () => void
}) {
  return (
    <Card className="flex flex-col gap-4 p-5" aria-live="polite">
      <div className="flex items-center gap-4">
        <ScoreRing score={result.overall} size={88} label="score" />
        <div className="grid flex-1 grid-cols-2 gap-2 text-sm sm:grid-cols-4">
          {Object.entries(result.scores).map(([name, value]) => (
            <div key={name} className="bg-muted rounded-lg px-3 py-2">
              <p className="text-muted-foreground text-xs capitalize">{name}</p>
              <p className="font-semibold">{value} / 10</p>
            </div>
          ))}
        </div>
      </div>
      <ul className="list-disc pl-5 text-sm">
        {result.feedback.map((f) => (
          <li key={f}>{f}</li>
        ))}
      </ul>
      {result.ideal_answer ? (
        <div className="border-border rounded-lg border p-3 text-sm">
          <p className="mb-1 font-medium">Ideal answer outline</p>
          <div className="prose-answer text-muted-foreground">
            <ReactMarkdown>{bulletsToMarkdown(result.ideal_answer)}</ReactMarkdown>
          </div>
          {result.citations.length ? (
            <p className="text-muted-foreground mt-2 text-xs">
              Sources: {result.citations.join(', ')}
            </p>
          ) : null}
        </div>
      ) : null}
      <div className="flex justify-end">
        {finished ? (
          <Button onClick={onReport}>See your report</Button>
        ) : (
          <Button onClick={onNext}>Next question</Button>
        )}
      </div>
    </Card>
  )
}
