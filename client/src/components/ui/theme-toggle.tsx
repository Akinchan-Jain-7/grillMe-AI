import { Monitor, Moon, Sun } from 'lucide-react'
import { useState } from 'react'

import { applyTheme, getTheme, LABEL, NEXT, type Theme } from '@/lib/theme'

import { Button } from './button'

export function ThemeToggle() {
  const [theme, setTheme] = useState<Theme>(getTheme)
  const Icon = theme === 'light' ? Sun : theme === 'dark' ? Moon : Monitor
  return (
    <Button
      variant="ghost"
      size="icon"
      aria-label={`${LABEL[theme]}. Click to change.`}
      title={LABEL[theme]}
      onClick={() => {
        const next = NEXT[theme]
        applyTheme(next)
        setTheme(next)
      }}
    >
      <Icon className="size-4" aria-hidden />
    </Button>
  )
}
