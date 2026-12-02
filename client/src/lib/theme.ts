/** Light / dark / system theme preference (stored per browser). */

export type Theme = 'system' | 'light' | 'dark'
const KEY = 'grillme.theme'
export const NEXT: Record<Theme, Theme> = { system: 'light', light: 'dark', dark: 'system' }
export const LABEL: Record<Theme, string> = {
  system: 'Theme: follows your system',
  light: 'Theme: light',
  dark: 'Theme: dark',
}

export function getTheme(): Theme {
  try {
    const saved = localStorage.getItem(KEY)
    return saved === 'light' || saved === 'dark' ? saved : 'system'
  } catch {
    return 'system'
  }
}

/** Sets <html class="light|dark">; "system" removes both and lets the OS decide. */
export function applyTheme(theme: Theme): void {
  const root = document.documentElement
  root.classList.remove('light', 'dark')
  if (theme !== 'system') root.classList.add(theme)
  try {
    if (theme === 'system') localStorage.removeItem(KEY)
    else localStorage.setItem(KEY, theme)
  } catch {
    // storage blocked: the choice lasts until reload
  }
}
