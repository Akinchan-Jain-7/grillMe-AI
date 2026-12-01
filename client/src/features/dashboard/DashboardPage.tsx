import { useQuery } from '@tanstack/react-query'
import { ArrowRight, PlayCircle } from 'lucide-react'
import { Link } from 'react-router'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { EmptyState, ErrorState, Skeleton } from '@/components/ui/feedback'
import { api, unwrap } from '@/lib/api'
import { formatDate, scoreTone, TYPE_NAMES } from '@/lib/format'

export default function DashboardPage() {
  const me = useQuery({
    queryKey: ['me'],
    queryFn: async () => unwrap(await api.GET('/api/v1/users/me')),
  })
  const recent = useQuery({
    queryKey: ['interviews', { limit: 10 }],
    queryFn: async () =>
      unwrap(await api.GET('/api/v1/interviews', { params: { query: { limit: 10 } } })),
  })

  const firstName = me.data?.full_name.split(' ')[0]

  return (
    <div className="flex flex-col gap-8">
      <section className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-semibold">
            {firstName ? `Hey ${firstName}, ready to get grilled?` : 'Ready to get grilled?'}
          </h1>
          <p className="text-muted-foreground">Practice beats panic. Start a mock interview.</p>
        </div>
        <Button asChild size="lg">
          <Link to="/app/setup">
            <PlayCircle className="size-5" aria-hidden /> Start an interview
          </Link>
        </Button>
      </section>

      <Card>
        <CardHeader>
          <CardTitle>Recent interviews</CardTitle>
        </CardHeader>
        <CardContent>
          {recent.isPending ? (
            <div className="flex flex-col gap-2">
              {[0, 1, 2].map((i) => (
                <Skeleton key={i} className="h-14" />
              ))}
            </div>
          ) : recent.isError ? (
            <ErrorState message={recent.error.message} onRetry={() => void recent.refetch()} />
          ) : recent.data.items.length === 0 ? (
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
              {recent.data.items.map((s) => {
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
                          {TYPE_NAMES[s.type] ?? s.type} · {s.difficulty} ·{' '}
                          {formatDate(s.created_at)}
                        </p>
                      </div>
                      <div className="flex shrink-0 items-center gap-3">
                        {finished && s.overall_score !== null ? (
                          <Badge tone={scoreTone(s.overall_score)}>
                            {s.overall_score.toFixed(1)} / 10
                          </Badge>
                        ) : (
                          <Badge tone="accent">{finished ? 'Finished' : 'In progress'}</Badge>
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
    </div>
  )
}
