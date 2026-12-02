import { useQuery } from '@tanstack/react-query'
import { ArrowRight, Flame, PlayCircle, Target } from 'lucide-react'
import { Link } from 'react-router'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { EmptyState, ErrorState, Skeleton } from '@/components/ui/feedback'
import { api, unwrap, useMe } from '@/lib/api'
import { formatDate, scoreTone, topicName, TYPE_NAMES } from '@/lib/format'

const tooltip = {
  contentStyle: { background: 'var(--card)', border: '1px solid var(--border)', borderRadius: 8 },
}

export default function DashboardPage() {
  const me = useMe()
  const dash = useQuery({
    queryKey: ['dashboard'],
    queryFn: async () => unwrap(await api.GET('/api/v1/dashboard')),
  })
  const firstName = me.data?.full_name.split(' ')[0]

  return (
    <div className="flex flex-col gap-6">
      <section className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-semibold">
            {firstName ? `Hey ${firstName}, ready to get grilled?` : 'Ready to get grilled?'}
          </h1>
          <p className="text-muted-foreground">Practice beats panic. Start a mock interview.</p>
        </div>
        <div className="flex gap-2">
          <Button asChild variant="secondary">
            <Link to="/app/practice">
              <Target className="size-4" aria-hidden /> Daily practice
            </Link>
          </Button>
          <Button asChild>
            <Link to="/app/setup">
              <PlayCircle className="size-4" aria-hidden /> Start an interview
            </Link>
          </Button>
        </div>
      </section>

      {dash.isPending ? (
        <div className="grid gap-4 lg:grid-cols-2">
          <Skeleton className="h-72" />
          <Skeleton className="h-72" />
        </div>
      ) : dash.isError ? (
        <ErrorState message={dash.error.message} onRetry={() => void dash.refetch()} />
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-3">
            <Stat label="Interviews this week" value={String(dash.data.sessions_this_week)} />
            <Stat
              label="Day streak"
              value={String(dash.data.streak_days)}
              icon={<Flame className="text-accent size-5" aria-hidden />}
            />
            <Stat
              label="Latest score"
              value={
                dash.data.score_trend.length
                  ? `${(dash.data.score_trend.at(-1)?.score ?? 0).toFixed(1)} / 10`
                  : '-'
              }
            />
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Score trend</CardTitle>
              </CardHeader>
              <CardContent className="h-64">
                {dash.data.score_trend.length < 2 ? (
                  <EmptyState
                    title="Not enough data yet"
                    description="Finish two interviews to see your trend."
                  />
                ) : (
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart
                      data={dash.data.score_trend.map((p) => ({ ...p, day: formatDate(p.date) }))}
                      margin={{ left: -20 }}
                    >
                      <CartesianGrid
                        strokeDasharray="3 3"
                        stroke="var(--border)"
                        vertical={false}
                      />
                      <XAxis
                        dataKey="day"
                        tick={{ fontSize: 11 }}
                        stroke="var(--muted-foreground)"
                      />
                      <YAxis
                        domain={[0, 10]}
                        tick={{ fontSize: 11 }}
                        stroke="var(--muted-foreground)"
                      />
                      <Tooltip {...tooltip} />
                      <Line
                        type="monotone"
                        dataKey="score"
                        stroke="var(--accent)"
                        strokeWidth={2}
                        dot={{ r: 3 }}
                      />
                    </LineChart>
                  </ResponsiveContainer>
                )}
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Topic mastery</CardTitle>
              </CardHeader>
              <CardContent className="h-64">
                {dash.data.mastery.length === 0 ? (
                  <EmptyState
                    title="No topics yet"
                    description="Answer interview or practice questions to build mastery."
                  />
                ) : (
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      layout="vertical"
                      data={dash.data.mastery.map((m) => ({ ...m, name: topicName(m.topic) }))}
                      margin={{ left: 40 }}
                    >
                      <CartesianGrid
                        strokeDasharray="3 3"
                        stroke="var(--border)"
                        horizontal={false}
                      />
                      <XAxis
                        type="number"
                        domain={[0, 10]}
                        tick={{ fontSize: 11 }}
                        stroke="var(--muted-foreground)"
                      />
                      <YAxis
                        type="category"
                        dataKey="name"
                        width={120}
                        tick={{ fontSize: 11 }}
                        stroke="var(--muted-foreground)"
                      />
                      <Tooltip {...tooltip} />
                      <Bar dataKey="score" fill="var(--accent)" radius={[0, 4, 4, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                )}
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardHeader className="flex-row items-center justify-between">
              <CardTitle>Recent interviews</CardTitle>
              <Link to="/app/history" className="text-accent text-sm hover:underline">
                See all
              </Link>
            </CardHeader>
            <CardContent>
              {dash.data.recent.length === 0 ? (
                <EmptyState
                  title="No interviews yet"
                  description="Your sessions and scores will show up here."
                  action={
                    <Button asChild variant="secondary" size="sm">
                      <Link to="/app/setup">Set up your first one</Link>
                    </Button>
                  }
                />
              ) : (
                <ul className="divide-border divide-y">
                  {dash.data.recent.map((s) => {
                    const finished = s.status === 'finished'
                    return (
                      <li key={s.id}>
                        <Link
                          to={finished ? `/app/report/${s.id}` : `/app/interview/${s.id}`}
                          className="hover:bg-muted flex items-center justify-between gap-4 rounded-lg px-2 py-3"
                        >
                          <div className="min-w-0">
                            <p className="truncate font-medium">{s.role}</p>
                            <p className="text-muted-foreground text-sm">
                              {TYPE_NAMES[s.type] ?? s.type} · {formatDate(s.created_at)}
                            </p>
                          </div>
                          <div className="flex shrink-0 items-center gap-3">
                            {finished && s.overall_score !== null ? (
                              <Badge tone={scoreTone(s.overall_score)}>
                                {s.overall_score.toFixed(1)} / 10
                              </Badge>
                            ) : (
                              <Badge tone="accent">In progress</Badge>
                            )}
                            <ArrowRight className="text-muted-foreground size-4" aria-hidden />
                          </div>
                        </Link>
                      </li>
                    )
                  })}
                </ul>
              )}
            </CardContent>
          </Card>
        </>
      )}
    </div>
  )
}

function Stat({ label, value, icon }: { label: string; value: string; icon?: React.ReactNode }) {
  return (
    <Card className="flex items-center justify-between p-4">
      <div>
        <p className="text-muted-foreground text-sm">{label}</p>
        <p className="text-2xl font-semibold">{value}</p>
      </div>
      {icon}
    </Card>
  )
}
