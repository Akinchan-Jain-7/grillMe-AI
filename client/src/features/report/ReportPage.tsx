import * as Accordion from '@radix-ui/react-accordion'
import { useQuery } from '@tanstack/react-query'
import { ChevronDown, PlayCircle, Target } from 'lucide-react'
import ReactMarkdown from 'react-markdown'
import { Link, useParams } from 'react-router'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { ErrorState, PageSpinner } from '@/components/ui/feedback'
import { ScoreRing } from '@/components/ui/score-ring'
import { api, unwrap } from '@/lib/api'
import { scoreTone, topicName } from '@/lib/format'

interface QuestionRow {
  turn_id: string
  index: number
  question: string
  is_followup: boolean
  topic: string
  answer: string | null
  skipped: boolean
  used_hint: boolean
  overall: number
  scores: Record<string, number>
  feedback: string | null
  ideal_answer: string | null
  citations: string[]
}

export default function ReportPage() {
  const { id = '' } = useParams()
  const report = useQuery({
    queryKey: ['report', id],
    queryFn: async () =>
      unwrap(
        await api.GET('/api/v1/interviews/{interview_id}/report', {
          params: { path: { interview_id: id } },
        }),
      ),
  })

  if (report.isPending) return <PageSpinner label="Building your report…" />
  if (report.isError)
    return <ErrorState message={report.error.message} onRetry={() => void report.refetch()} />

  const r = report.data
  const questions = r.per_question as unknown as QuestionRow[]
  const chart = Object.entries(r.per_topic).map(([topic, score]) => ({
    topic: topicName(topic),
    score,
  }))

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-semibold">Your interview report</h1>
          <p className="text-muted-foreground">
            {r.answered} answered · {r.skipped} skipped
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {r.weak_topics.length ? (
            <Button asChild variant="secondary">
              <Link to="/app/practice">
                <Target className="size-4" aria-hidden /> Practice weak topics
              </Link>
            </Button>
          ) : null}
          <Button asChild>
            <Link to="/app/setup">
              <PlayCircle className="size-4" aria-hidden /> Go again
            </Link>
          </Button>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="flex flex-col items-center justify-center gap-3 p-6">
          <ScoreRing score={r.overall_score} size={140} label="overall" />
          <p className="text-muted-foreground text-center text-sm">Average across all answers</p>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Score by topic</CardTitle>
          </CardHeader>
          <CardContent>
            {chart.length ? (
              <div className="h-56" aria-label="Bar chart of average score per topic" role="img">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chart} margin={{ left: -20 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
                    <XAxis
                      dataKey="topic"
                      tick={{ fontSize: 12 }}
                      stroke="var(--muted-foreground)"
                    />
                    <YAxis
                      domain={[0, 10]}
                      tick={{ fontSize: 12 }}
                      stroke="var(--muted-foreground)"
                    />
                    <Tooltip
                      contentStyle={{
                        background: 'var(--card)',
                        border: '1px solid var(--border)',
                        borderRadius: 8,
                      }}
                    />
                    <Bar dataKey="score" fill="var(--accent)" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <p className="text-muted-foreground text-sm">No answered questions yet.</p>
            )}
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-6 md:grid-cols-3">
        <SummaryList
          title="Strengths"
          items={r.strengths.map(topicName)}
          empty="Keep practising to build some."
        />
        <SummaryList
          title="Weak topics"
          items={r.weak_topics.map(topicName)}
          empty="Nothing below 5/10. Nice."
        />
        <SummaryList title="What to do next" items={r.next_steps} empty="" />
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Question by question</CardTitle>
        </CardHeader>
        <CardContent>
          <Accordion.Root type="multiple" className="flex flex-col gap-2">
            {questions.map((q) => (
              <Accordion.Item
                key={q.turn_id}
                value={q.turn_id}
                className="border-border rounded-lg border"
              >
                <Accordion.Header>
                  <Accordion.Trigger className="group flex w-full items-center gap-3 p-4 text-left">
                    <Badge tone={scoreTone(q.overall)}>{q.overall.toFixed(1)}</Badge>
                    <span className="flex-1 text-sm font-medium">
                      {q.is_followup ? <span className="text-accent">Follow-up · </span> : null}
                      {q.question}
                    </span>
                    <ChevronDown
                      className="size-4 shrink-0 transition-transform group-data-[state=open]:rotate-180"
                      aria-hidden
                    />
                  </Accordion.Trigger>
                </Accordion.Header>
                <Accordion.Content className="flex flex-col gap-3 px-4 pb-4 text-sm">
                  <p className="text-muted-foreground text-xs">
                    {topicName(q.topic)}
                    {q.used_hint ? ' · hint used' : ''}
                  </p>
                  <div>
                    <p className="font-medium">Your answer</p>
                    <p className="text-muted-foreground whitespace-pre-wrap">
                      {q.skipped ? 'Skipped' : q.answer}
                    </p>
                  </div>
                  {q.feedback ? (
                    <div>
                      <p className="font-medium">Feedback</p>
                      <ul className="text-muted-foreground list-disc pl-5">
                        {q.feedback.split('\n').map((f) => (
                          <li key={f}>{f}</li>
                        ))}
                      </ul>
                    </div>
                  ) : null}
                  {q.ideal_answer ? (
                    <div>
                      <p className="font-medium">Ideal answer outline</p>
                      <div className="prose-answer text-muted-foreground">
                        <ReactMarkdown>{q.ideal_answer}</ReactMarkdown>
                      </div>
                    </div>
                  ) : null}
                  {q.citations.length ? (
                    <p className="text-muted-foreground text-xs">
                      Sources: {q.citations.join(', ')}
                    </p>
                  ) : null}
                </Accordion.Content>
              </Accordion.Item>
            ))}
          </Accordion.Root>
        </CardContent>
      </Card>
    </div>
  )
}

function SummaryList({ title, items, empty }: { title: string; items: string[]; empty: string }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
      </CardHeader>
      <CardContent>
        {items.length ? (
          <ul className="text-muted-foreground list-disc pl-5 text-sm">
            {items.map((i) => (
              <li key={i}>{i}</li>
            ))}
          </ul>
        ) : (
          <p className="text-muted-foreground text-sm">{empty}</p>
        )}
      </CardContent>
    </Card>
  )
}
