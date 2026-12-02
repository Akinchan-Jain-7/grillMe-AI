import { useMutation, useQuery } from '@tanstack/react-query'
import { PlayCircle, Share2, Target } from 'lucide-react'
import { Link, useParams } from 'react-router'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import { ErrorState, PageSpinner } from '@/components/ui/feedback'
import { api, unwrap } from '@/lib/api'
import { formatDate } from '@/lib/format'

import { ReportView } from './ReportView'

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

  const share = useMutation({
    mutationFn: async () =>
      unwrap(
        await api.POST('/api/v1/interviews/{interview_id}/share', {
          params: { path: { interview_id: id } },
        }),
      ),
    onSuccess: async (link) => {
      const url = `${window.location.origin}${link.path}`
      try {
        await navigator.clipboard.writeText(url)
        toast.success(`Read-only link copied. It works until ${formatDate(link.expires_at)}.`)
      } catch {
        toast.message('Share this read-only link', { description: url, duration: 20_000 })
      }
    },
    onError: (e) => toast.error(e.message),
  })

  if (report.isPending) return <PageSpinner label="Building your report…" />
  if (report.isError)
    return <ErrorState message={report.error.message} onRetry={() => void report.refetch()} />

  const r = report.data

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
          <Button
            variant="ghost"
            loading={share.isPending}
            onClick={() => {
              share.mutate()
            }}
            title="Anyone with the link can read this report (your answers included) for 7 days"
          >
            <Share2 className="size-4" aria-hidden /> Share
          </Button>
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

      <ReportView report={r} />
    </div>
  )
}
