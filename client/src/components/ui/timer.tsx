import { Clock } from 'lucide-react'
import { useEffect, useState } from 'react'

import { formatSeconds } from '@/lib/format'

import { cn } from './cn'

/** Counts up from when `startedAt` changes; turns amber after `softLimit` seconds. */
export function Timer({
  startedAt,
  softLimit = 180,
  label = 'Time on this question',
}: {
  startedAt: number
  softLimit?: number
  label?: string
}) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const id = setInterval(() => {
      setNow(Date.now())
    }, 1000)
    return () => {
      clearInterval(id)
    }
  }, [startedAt])
  const seconds = Math.max(0, Math.floor((now - startedAt) / 1000))
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1 font-mono text-sm tabular-nums',
        seconds > softLimit ? 'text-warning' : 'text-muted-foreground',
      )}
      aria-label={`${label}: ${formatSeconds(seconds)}`}
    >
      <Clock className="size-4" aria-hidden />
      {formatSeconds(seconds)}
    </span>
  )
}
