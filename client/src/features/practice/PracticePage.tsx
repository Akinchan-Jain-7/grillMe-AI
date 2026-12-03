import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CheckCircle2 } from 'lucide-react'
import { useState } from 'react'
import ReactMarkdown from 'react-markdown'
import { toast } from 'sonner'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { EmptyState, ErrorState, Skeleton } from '@/components/ui/feedback'
import { Textarea } from '@/components/ui/input'
import { ScoreRing } from '@/components/ui/score-ring'
import { api, unwrap, type Schemas } from '@/lib/api'
import { bulletsToMarkdown, topicName } from '@/lib/format'

export default function PracticePage() {
  const today = useQuery({
    queryKey: ['practice'],
    queryFn: async () => unwrap(await api.GET('/api/v1/practice/today')),
  })

  if (today.isPending) {
    return (
      <div className="flex flex-col gap-4">
        {[0, 1, 2].map((i) => (
          <Skeleton key={i} className="h-40" />
        ))}
      </div>
    )
  }
  if (today.isError)
    return <ErrorState message={today.error.message} onRetry={() => void today.refetch()} />

  const items = today.data.items
  const done = items.filter((i) => i.attempt).length

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-6">
      <div>
        <h1 className="text-2xl font-semibold">Daily practice</h1>
        <p className="text-muted-foreground">
          Five questions from your weakest and due topics. Come back tomorrow for a fresh set.
        </p>
        {items.length ? (
          <p className="mt-2 text-sm">
            <Badge tone={done === items.length ? 'good' : 'accent'}>
              {done} of {items.length} done
            </Badge>
          </p>
        ) : null}
      </div>
      {items.length === 0 ? (
        <EmptyState
          title="No practice questions yet"
          description="The knowledge base may not be loaded on this server."
        />
      ) : (
        items.map((item, i) => <PracticeCard key={item.question_id} item={item} number={i + 1} />)
      )}
    </div>
  )
}

function PracticeCard({ item, number }: { item: Schemas['PracticeItem']; number: number }) {
  const queryClient = useQueryClient()
  const [text, setText] = useState('')
  const submit = useMutation({
    mutationFn: async () =>
      unwrap(
        await api.POST('/api/v1/practice/{question_id}/answer', {
          params: { path: { question_id: item.question_id } },
          body: { text },
        }),
      ),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['practice'] })
      void queryClient.invalidateQueries({ queryKey: ['dashboard'] })
    },
    onError: (e) => toast.error(e.message),
  })
  const attempt = item.attempt

  return (
    <Card className="flex flex-col gap-4 p-5">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-muted-foreground text-sm font-medium">#{number}</span>
        <Badge tone="accent">{topicName(item.topic)}</Badge>
        <Badge>{item.difficulty}</Badge>
        {attempt ? (
          <CheckCircle2 className="text-success ml-auto size-5" aria-label="Answered" />
        ) : null}
      </div>
      <p className="text-lg leading-relaxed">{item.text}</p>
      {attempt ? (
        <div className="flex flex-col gap-3 sm:flex-row sm:items-start">
          <ScoreRing score={attempt.overall} size={80} label="score" />
          <div className="flex flex-1 flex-col gap-2 text-sm">
            <ul className="list-disc pl-5">
              {attempt.feedback.map((f) => (
                <li key={f}>{f}</li>
              ))}
            </ul>
            <div className="prose-answer text-muted-foreground">
              <ReactMarkdown>{bulletsToMarkdown(attempt.ideal_answer)}</ReactMarkdown>
            </div>
          </div>
        </div>
      ) : (
        <>
          <label htmlFor={`answer-${item.question_id}`} className="sr-only">
            Your answer
          </label>
          <Textarea
            id={`answer-${item.question_id}`}
            value={text}
            maxLength={6000}
            placeholder="Your answer…"
            onChange={(e) => {
              setText(e.target.value)
            }}
          />
          <div className="flex justify-end">
            <Button
              disabled={!text.trim()}
              loading={submit.isPending}
              onClick={() => {
                submit.mutate()
              }}
            >
              Check my answer
            </Button>
          </div>
        </>
      )}
    </Card>
  )
}
