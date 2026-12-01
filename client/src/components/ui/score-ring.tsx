import { scoreTone } from '@/lib/format'

import { cn } from './cn'

const TONE_COLOR = { good: 'var(--success)', ok: 'var(--warning)', weak: 'var(--danger)' }

/** Circular score indicator. `outOf` is 10 for answers and 100 for match scores. */
export function ScoreRing({
  score,
  outOf = 10,
  size = 112,
  label,
  className,
}: {
  score: number
  outOf?: number
  size?: number
  label?: string
  className?: string
}) {
  const stroke = Math.max(6, size / 12)
  const radius = (size - stroke) / 2
  const circumference = 2 * Math.PI * radius
  const ratio = Math.max(0, Math.min(1, score / outOf))
  const color = TONE_COLOR[scoreTone(score, outOf)]
  const text = outOf === 100 ? `${Math.round(score)}` : score.toFixed(1)
  return (
    <div
      className={cn('relative inline-flex items-center justify-center', className)}
      style={{ width: size, height: size }}
      role="img"
      aria-label={`${label ?? 'Score'}: ${text} out of ${outOf}`}
    >
      <svg width={size} height={size} className="-rotate-90">
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke="var(--muted)"
          strokeWidth={stroke}
        />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke={color}
          strokeWidth={stroke}
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={circumference * (1 - ratio)}
          style={{ transition: 'stroke-dashoffset 600ms ease' }}
        />
      </svg>
      <div className="absolute flex flex-col items-center">
        <span className="font-semibold" style={{ fontSize: size / 4 }}>
          {text}
        </span>
        {label ? <span className="text-muted-foreground text-xs">{label}</span> : null}
      </div>
    </div>
  )
}
