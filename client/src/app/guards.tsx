import { Navigate, Outlet, useLocation } from 'react-router'

import { PageSpinner } from '@/components/ui/feedback'
import { useMe } from '@/lib/api'
import { useIsAuthenticated } from '@/lib/auth'

import { NotFoundPage } from './errors'

/** Pages under /app need a session; otherwise go to /login and come back afterwards. */
export function RequireAuth() {
  const authed = useIsAuthenticated()
  const location = useLocation()
  if (!authed) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />
  }
  return <Outlet />
}

/** Login/register pages bounce signed-in users to the app. */
export function GuestOnly() {
  const authed = useIsAuthenticated()
  if (authed) return <Navigate to="/app" replace />
  return <Outlet />
}

/** Admin pages: non-admins see the normal 404 page (the UI doesn't advertise admin routes). */
export function RequireAdmin() {
  const me = useMe()
  if (me.isPending) return <PageSpinner />
  if (me.data?.role !== 'admin') return <NotFoundPage />
  return <Outlet />
}
