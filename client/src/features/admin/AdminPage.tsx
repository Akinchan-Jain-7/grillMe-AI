import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { RefreshCw } from 'lucide-react'
import { useState } from 'react'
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
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { ConfirmDialog } from '@/components/ui/dialog'
import { EmptyState, ErrorState, Skeleton } from '@/components/ui/feedback'
import { api, unwrap } from '@/lib/api'

const tooltip = {
  contentStyle: { background: 'var(--card)', border: '1px solid var(--border)', borderRadius: 8 },
}

export default function AdminPage() {
  const queryClient = useQueryClient()
  const [days, setDays] = useState(14)
  const usage = useQuery({
    queryKey: ['admin-usage', days],
    queryFn: async () =>
      unwrap(await api.GET('/api/v1/admin/usage', { params: { query: { days } } })),
  })
  const reingest = useMutation({
    mutationFn: async () => unwrap(await api.POST('/api/v1/admin/reingest')),
    onSuccess: (r) => {
      toast.success(
        `Knowledge base v${String(r.kb_version)}: ${String(r.chunks_embedded)} chunks and ${String(r.questions_embedded)} questions re-embedded.`,
      )
      void queryClient.invalidateQueries({ queryKey: ['admin-usage'] })
    },
    onError: (e) => toast.error(e.message),
  })

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-semibold">Admin</h1>
          <p className="text-muted-foreground">AI usage, cost and cache efficiency.</p>
        </div>
        <div className="flex items-center gap-2">
          <label htmlFor="days" className="text-muted-foreground text-sm">
            Range
          </label>
          <select
            id="days"
            className="border-input bg-background h-9 rounded-lg border px-2 text-sm"
            value={days}
            onChange={(e) => {
              setDays(Number(e.target.value))
            }}
          >
            <option value={7}>7 days</option>
            <option value={14}>14 days</option>
            <option value={30}>30 days</option>
          </select>
          <ConfirmDialog
            trigger={
              <Button variant="secondary" loading={reingest.isPending}>
                <RefreshCw className="size-4" aria-hidden /> Re-ingest
              </Button>
            }
            title="Re-ingest the knowledge base?"
            description="Re-reads the notes and question bank, embeds only what changed and bumps the KB version (cached retrieval results are invalidated)."
            confirmLabel="Re-ingest"
            onConfirm={() => {
              reingest.mutate()
            }}
          />
        </div>
      </div>

      {usage.isPending ? (
        <Skeleton className="h-80" />
      ) : usage.isError ? (
        <ErrorState message={usage.error.message} onRetry={() => void usage.refetch()} />
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
            {[
              ['AI calls', usage.data.total_calls.toLocaleString()],
              ['Tokens', usage.data.total_tokens.toLocaleString()],
              ['Cost', `$${usage.data.total_cost_usd.toFixed(4)}`],
              ['Cache hit rate', `${(usage.data.cache_hit_rate * 100).toFixed(0)}%`],
              ['Users', usage.data.users.toLocaleString()],
            ].map(([label, value]) => (
              <Card key={label} className="p-4">
                <p className="text-muted-foreground text-sm">{label}</p>
                <p className="text-2xl font-semibold">{value}</p>
              </Card>
            ))}
          </div>
          {usage.data.per_day.length === 0 ? (
            <EmptyState title="No AI calls in this range" />
          ) : (
            <div className="grid gap-6 lg:grid-cols-2">
              <Card>
                <CardHeader>
                  <CardTitle>Cost per day (USD)</CardTitle>
                </CardHeader>
                <CardContent className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={usage.data.per_day} margin={{ left: -10 }}>
                      <CartesianGrid
                        strokeDasharray="3 3"
                        stroke="var(--border)"
                        vertical={false}
                      />
                      <XAxis
                        dataKey="date"
                        tick={{ fontSize: 11 }}
                        stroke="var(--muted-foreground)"
                      />
                      <YAxis tick={{ fontSize: 11 }} stroke="var(--muted-foreground)" />
                      <Tooltip {...tooltip} />
                      <Bar dataKey="cost_usd" fill="var(--accent)" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </CardContent>
              </Card>
              <Card>
                <CardHeader>
                  <CardTitle>Cache hit rate</CardTitle>
                </CardHeader>
                <CardContent className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={usage.data.per_day} margin={{ left: -10 }}>
                      <CartesianGrid
                        strokeDasharray="3 3"
                        stroke="var(--border)"
                        vertical={false}
                      />
                      <XAxis
                        dataKey="date"
                        tick={{ fontSize: 11 }}
                        stroke="var(--muted-foreground)"
                      />
                      <YAxis
                        domain={[0, 1]}
                        tick={{ fontSize: 11 }}
                        stroke="var(--muted-foreground)"
                      />
                      <Tooltip {...tooltip} />
                      <Line
                        type="monotone"
                        dataKey="cache_hit_rate"
                        stroke="var(--accent)"
                        strokeWidth={2}
                      />
                    </LineChart>
                  </ResponsiveContainer>
                </CardContent>
              </Card>
            </div>
          )}
          <Card>
            <CardHeader>
              <CardTitle>By feature</CardTitle>
            </CardHeader>
            <CardContent>
              <table className="w-full text-sm">
                <caption className="sr-only">AI usage by feature</caption>
                <thead className="text-muted-foreground text-left">
                  <tr>
                    <th className="py-2 font-medium">Feature</th>
                    <th className="py-2 text-right font-medium">Calls</th>
                    <th className="py-2 text-right font-medium">Tokens</th>
                    <th className="py-2 text-right font-medium">Cost</th>
                    <th className="hidden py-2 text-right font-medium sm:table-cell">
                      Avg latency
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-border divide-y">
                  {usage.data.per_feature.map((f) => (
                    <tr key={f.feature}>
                      <td className="py-2">{f.feature}</td>
                      <td className="py-2 text-right">{f.calls}</td>
                      <td className="py-2 text-right">{f.tokens.toLocaleString()}</td>
                      <td className="py-2 text-right">${f.cost_usd.toFixed(4)}</td>
                      <td className="hidden py-2 text-right sm:table-cell">
                        {f.avg_latency_ms} ms
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>
        </>
      )}
    </div>
  )
}
