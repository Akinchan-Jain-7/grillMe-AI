import type { Ref } from 'react'

import { cn } from '@/components/ui/cn'

export type RoomMood = 'waiting' | 'thinking' | 'speaking' | 'listening'

/** The interviewer's face. The room sets the CSS variable `--level` (0..1) on `ref` many times a
 *  second from the audio, so the mouth and the ring follow the sound without re-rendering. */
export function InterviewerAvatar({ mood, ref }: { mood: RoomMood; ref?: Ref<HTMLDivElement> }) {
  return (
    <div ref={ref} className="relative grid size-44 place-items-center sm:size-56" aria-hidden>
      <div
        className={cn(
          'absolute inset-0 rounded-full transition-colors',
          mood === 'speaking' && 'bg-accent/30',
          mood === 'listening' && 'bg-success/30',
          mood === 'thinking' && 'bg-accent/15 animate-pulse motion-reduce:animate-none',
        )}
        style={{ transform: 'scale(calc(1 + var(--level, 0) * 0.1))' }}
      />
      <svg viewBox="0 0 200 200" className="relative size-40 rounded-full sm:size-52">
        <rect width="200" height="200" fill="#3f2a1d" />
        {/* shoulders, shirt and neck */}
        <path d="M20 200c4-38 36-54 80-54s76 16 80 54z" fill="#1f2937" />
        <path d="M84 146h32l-16 26z" fill="#f5f5f4" />
        <rect x="86" y="122" width="28" height="30" rx="12" fill="#d9a07a" />
        {/* head and hair */}
        <ellipse cx="100" cy="92" rx="40" ry="46" fill="#e8b48f" />
        <path
          d="M56 92c-4-40 18-58 44-58s48 18 44 58c-6-22-16-32-30-34-20 8-46 6-58 34z"
          fill="#241610"
        />
        {/* eyes look up while thinking */}
        <g
          fill="#241610"
          className="transition-transform duration-300"
          style={{ transform: mood === 'thinking' ? 'translate(3px, -4px)' : undefined }}
        >
          <circle cx="84" cy="92" r="4.5" />
          <circle cx="116" cy="92" r="4.5" />
        </g>
        <path d="M75 81q9-6 18-1M107 80q9-5 18 1" stroke="#241610" strokeWidth="3" fill="none" />
        {/* mouth: opens with the voice */}
        {mood === 'speaking' ? (
          <ellipse
            cx="100"
            cy="117"
            rx="10"
            ry="8"
            fill="#7f1d1d"
            style={{
              transformOrigin: '100px 117px',
              transform: 'scaleY(calc(0.25 + var(--level, 0) * 1.1))',
            }}
          />
        ) : (
          <path d="M89 115q11 8 22 0" stroke="#7f1d1d" strokeWidth="3.5" fill="none" />
        )}
      </svg>
    </div>
  )
}
