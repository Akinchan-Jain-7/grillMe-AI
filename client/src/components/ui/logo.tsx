import { Flame } from 'lucide-react'

import { cn } from './cn'

/** `compact` hides the wordmark on phones (icon only) to leave room for navigation. */
export function Logo({ className, compact = false }: { className?: string; compact?: boolean }) {
  return (
    <span className={cn('inline-flex items-center gap-2 font-semibold tracking-tight', className)}>
      <span className="bg-accent text-accent-foreground inline-flex size-7 items-center justify-center rounded-lg">
        <Flame className="size-4" aria-hidden />
      </span>
      <span className={compact ? 'hidden sm:inline' : undefined}>
        GrillMe <span className="text-accent">AI</span>
      </span>
    </span>
  )
}
