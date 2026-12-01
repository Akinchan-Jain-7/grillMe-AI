import { Check, X } from 'lucide-react'

import { cn } from './cn'

export function SkillChip({ skill, matched }: { skill: string; matched: boolean }) {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs font-medium',
        matched
          ? 'border-success/30 bg-success/10 text-success'
          : 'border-danger/30 bg-danger/10 text-danger',
      )}
    >
      {matched ? <Check className="size-3" aria-hidden /> : <X className="size-3" aria-hidden />}
      <span className="sr-only">{matched ? 'Has' : 'Missing'}: </span>
      {skill}
    </span>
  )
}
