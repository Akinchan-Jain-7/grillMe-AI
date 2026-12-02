import { useQuery } from '@tanstack/react-query'
import { Link, useParams } from 'react-router'

import { Button } from '@/components/ui/button'
import { ErrorState, PageSpinner } from '@/components/ui/feedback'
import { api, unwrap } from '@/lib/api'
import { formatDate, TYPE_NAMES } from '@/lib/format'

import { ReportView } from './ReportView'

/** Public, read-only report opened from a share link (no account needed). */
export default function SharedReportPage() {
  const { token = '' } = useParams()
  const shared = useQuery({
    queryKey: ['shared-report', token],
    queryFn: async () =>
      unwrap(await api.GET('/api/v1/interviews/shared/{token}', { params: { path: { token } } })),
    retry: false,
  })

  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-6 px-4 py-8">
      {shared.isPending ? (
        <PageSpinner label="Loading the shared report…" />
      ) : shared.isError ? (
        <ErrorState message={shared.error.message} />
      ) : (
        <>
          <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
            <div>
              <h1 className="text-2xl font-semibold">Shared interview report</h1>
              <p className="text-muted-foreground">
                {shared.data.role} · {TYPE_NAMES[shared.data.type] ?? shared.data.type}
                {shared.data.finished_at ? ` · ${formatDate(shared.data.finished_at)}` : ''}
              </p>
            </div>
            <Button asChild>
              <Link to="/register">Get grilled yourself</Link>
            </Button>
          </div>
          <ReportView report={shared.data.report} />
        </>
      )}
    </div>
  )
}
