import { Flame } from 'lucide-react'

import { cn } from './cn'

export function Logo({ className }: { className?: string }) {
  return (
    <span className={cn('inline-flex items-center gap-2 font-semibold tracking-tight', className)}>
      <span className="bg-accent text-accent-foreground inline-flex size-7 items-center justify-center rounded-lg">
        <Flame className="size-4" aria-hidden />
      </span>
      GrillMe <span className="text-accent">AI</span>
    </span>
  )
}
