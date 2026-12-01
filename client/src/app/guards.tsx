import { Navigate, Outlet, useLocation } from 'react-router'

import { useIsAuthenticated } from '@/lib/auth'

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
