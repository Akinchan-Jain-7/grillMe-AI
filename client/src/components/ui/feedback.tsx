/** Loading, empty and error states used on every screen. */
import { AlertTriangle, Inbox, Loader2 } from 'lucide-react'
import type { ReactNode } from 'react'

import { Button } from './button'
import { cn } from './cn'

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn('bg-muted animate-pulse rounded-lg', className)} aria-hidden />
}

export function PageSpinner({ label = 'Loading…' }: { label?: string }) {
  return (
    <div className="text-muted-foreground flex min-h-[40vh] items-center justify-center gap-2">
      <Loader2 className="size-5 animate-spin" aria-hidden />
      <span>{label}</span>
    </div>
  )
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string
  description?: string
  action?: ReactNode
}) {
  return (
    <div className="border-border flex flex-col items-center gap-3 rounded-xl border border-dashed p-10 text-center">
      <Inbox className="text-muted-foreground size-8" aria-hidden />
      <div>
        <p className="font-medium">{title}</p>
        {description ? <p className="text-muted-foreground text-sm">{description}</p> : null}
      </div>
      {action}
    </div>
  )
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div
      role="alert"
      className="border-danger/30 bg-danger/5 flex flex-col items-center gap-3 rounded-xl border p-8 text-center"
    >
      <AlertTriangle className="text-danger size-7" aria-hidden />
      <p className="text-sm">{message}</p>
      {onRetry ? (
        <Button variant="secondary" size="sm" onClick={onRetry}>
          Try again
        </Button>
      ) : null}
    </div>
  )
}
