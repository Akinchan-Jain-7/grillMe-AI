import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { EmptyState, ErrorState, Skeleton } from '@/components/ui/feedback'
import { api, unwrap } from '@/lib/api'
import { formatDate, scoreTone, TYPE_NAMES } from '@/lib/format'

const PAGE = 10

export default function HistoryPage() {
  const [offset, setOffset] = useState(0)
  const list = useQuery({
    queryKey: ['interviews', { limit: PAGE, offset }],
    queryFn: async () =>
      unwrap(await api.GET('/api/v1/interviews', { params: { query: { limit: PAGE, offset } } })),
    placeholderData: keepPreviousData,
  })

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-semibold">Interview history</h1>
        <p className="text-muted-foreground">Every session you've done, newest first.</p>
      </div>
      <Card className="p-2">
        {list.isPending ? (
          <div className="flex flex-col gap-2 p-3">
            {[0, 1, 2, 3].map((i) => (
              <Skeleton key={i} className="h-14" />
            ))}
          </div>
        ) : list.isError ? (
          <ErrorState message={list.error.message} onRetry={() => void list.refetch()} />
        ) : list.data.items.length === 0 ? (
          <EmptyState
            title="No interviews yet"
            action={
              <Button asChild size="sm" variant="secondary">
                <Link to="/app/setup">Start your first one</Link>
              </Button>
            }
          />
        ) : (
          <table className="w-full text-sm">
            <caption className="sr-only">Your interviews</caption>
            <thead className="text-muted-foreground text-left">
              <tr>
                <th className="p-3 font-medium">Role</th>
                <th className="hidden p-3 font-medium sm:table-cell">Type</th>
                <th className="hidden p-3 font-medium sm:table-cell">Date</th>
                <th className="p-3 text-right font-medium">Score</th>
              </tr>
            </thead>
            <tbody className="divide-border divide-y">
              {list.data.items.map((s) => {
                const finished = s.status === 'finished'
                return (
                  <tr key={s.id} className="hover:bg-muted">
                    <td className="p-3">
                      <Link
                        className="font-medium hover:underline"
                        to={finished ? `/app/report/${s.id}` : `/app/interview/${s.id}`}
                      >
                        {s.role}
                      </Link>
                      <p className="text-muted-foreground text-xs sm:hidden">
                        {TYPE_NAMES[s.type] ?? s.type} · {formatDate(s.created_at)}
                      </p>
                    </td>
                    <td className="hidden p-3 sm:table-cell">{TYPE_NAMES[s.type] ?? s.type}</td>
                    <td className="hidden p-3 sm:table-cell">{formatDate(s.created_at)}</td>
                    <td className="p-3 text-right">
                      {finished && s.overall_score !== null ? (
                        <Badge tone={scoreTone(s.overall_score)}>
                          {s.overall_score.toFixed(1)}
                        </Badge>
                      ) : (
                        <Badge tone="accent">In progress</Badge>
                      )}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        )}
      </Card>
      {list.data && list.data.total > PAGE ? (
        <div className="flex items-center justify-between text-sm">
          <span className="text-muted-foreground">
            {offset + 1}-{Math.min(offset + PAGE, list.data.total)} of {list.data.total}
          </span>
          <div className="flex gap-2">
            <Button
              variant="secondary"
              size="sm"
              disabled={offset === 0}
              onClick={() => {
                setOffset(Math.max(0, offset - PAGE))
              }}
            >
              Previous
            </Button>
            <Button
              variant="secondary"
              size="sm"
              disabled={offset + PAGE >= list.data.total}
              onClick={() => {
                setOffset(offset + PAGE)
              }}
            >
              Next
            </Button>
          </div>
        </div>
      ) : null}
    </div>
  )
}
