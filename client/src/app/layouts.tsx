import { useQueryClient } from '@tanstack/react-query'
import {
  History,
  LayoutDashboard,
  LogOut,
  PlayCircle,
  Settings,
  Shield,
  Target,
} from 'lucide-react'
import { Link, NavLink, Outlet, useNavigate } from 'react-router'

import { Button } from '@/components/ui/button'
import { cn } from '@/components/ui/cn'
import { Logo } from '@/components/ui/logo'
import { ThemeToggle } from '@/components/ui/theme-toggle'
import { API_BASE, useMe, useServerWaking } from '@/lib/api'
import { clearTokens, getRefreshToken, useIsAuthenticated } from '@/lib/auth'

function WakingBanner() {
  const waking = useServerWaking()
  if (!waking) return null
  return (
    <div role="status" className="bg-accent-soft text-accent py-2 text-center text-sm">
      Waking up the server… free hosting naps when idle, this takes a few seconds.
    </div>
  )
}

export function PublicLayout() {
  const authed = useIsAuthenticated()
  return (
    <div className="flex min-h-dvh flex-col">
      <WakingBanner />
      <header className="mx-auto flex w-full max-w-6xl items-center justify-between px-4 py-4">
        <Link to="/" aria-label="GrillMe AI home">
          <Logo />
        </Link>
        <nav className="flex items-center gap-2">
          <ThemeToggle />
          {authed ? (
            <Button asChild size="sm">
              <Link to="/app">Open app</Link>
            </Button>
          ) : (
            <>
              <Button asChild variant="ghost" size="sm">
                <Link to="/login">Log in</Link>
              </Button>
              <Button asChild size="sm">
                <Link to="/register">Sign up</Link>
              </Button>
            </>
          )}
        </nav>
      </header>
      <main className="flex-1">
        <Outlet />
      </main>
      <footer className="border-border text-muted-foreground border-t py-6 text-center text-xs">
        GrillMe AI · The AI interviewer that grills you on your own resume.
      </footer>
    </div>
  )
}

const NAV = [
  { to: '/app', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/app/setup', label: 'New interview', icon: PlayCircle, end: false },
  { to: '/app/practice', label: 'Practice', icon: Target, end: false },
  { to: '/app/history', label: 'History', icon: History, end: false },
  { to: '/app/settings', label: 'Settings', icon: Settings, end: false },
]
const ADMIN_NAV = { to: '/admin', label: 'Admin', icon: Shield, end: false }

export function AppLayout() {
  const me = useMe()
  const navigate = useNavigate()
  const queryClient = useQueryClient()

  async function logout() {
    const refresh = getRefreshToken()
    if (refresh) {
      await fetch(`${API_BASE}/auth/logout`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: refresh }),
      }).catch(() => undefined)
    }
    clearTokens()
    queryClient.clear()
    void navigate('/login')
  }

  return (
    <div className="flex min-h-dvh flex-col">
      <WakingBanner />
      <header className="border-border bg-background/90 sticky top-0 z-30 border-b backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-2 px-4 py-3">
          <Link to="/app" aria-label="Dashboard">
            <Logo compact />
          </Link>
          <nav className="flex items-center gap-1" aria-label="Main">
            {(me.data?.role === 'admin' ? [...NAV, ADMIN_NAV] : NAV).map(
              ({ to, label, icon: Icon, end }) => (
                <NavLink
                  key={to}
                  to={to}
                  end={end}
                  aria-label={label}
                  className={({ isActive }) =>
                    cn(
                      'inline-flex items-center gap-2 rounded-lg px-2 py-2 text-sm font-medium sm:px-3',
                      isActive
                        ? 'bg-muted text-foreground'
                        : 'text-muted-foreground hover:bg-muted',
                    )
                  }
                >
                  <Icon className="size-4" aria-hidden />
                  <span className="hidden lg:inline">{label}</span>
                </NavLink>
              ),
            )}
            <ThemeToggle />
            <Button variant="ghost" size="sm" onClick={() => void logout()} aria-label="Log out">
              <LogOut className="size-4" aria-hidden />
              <span className="hidden sm:inline">Log out</span>
            </Button>
          </nav>
        </div>
      </header>
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8">
        <Outlet />
      </main>
    </div>
  )
}
