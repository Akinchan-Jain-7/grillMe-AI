import { createBrowserRouter } from 'react-router'

import { NotFoundPage, RouteErrorPage } from './errors'
import { GuestOnly, RequireAdmin, RequireAuth } from './guards'
import { AppLayout, PublicLayout } from './layouts'

/** Every page is lazy-loaded so the landing page stays small. */
function page(load: () => Promise<{ default: React.ComponentType }>) {
  return async () => ({ Component: (await load()).default })
}

export const router = createBrowserRouter([
  {
    errorElement: <RouteErrorPage />,
    children: [
      {
        element: <PublicLayout />,
        children: [
          { index: true, lazy: page(() => import('@/features/landing/LandingPage')) },
          {
            element: <GuestOnly />,
            children: [
              { path: 'login', lazy: page(() => import('@/features/auth/LoginPage')) },
              { path: 'register', lazy: page(() => import('@/features/auth/RegisterPage')) },
            ],
          },
          { path: 'forgot', lazy: page(() => import('@/features/auth/ForgotPage')) },
          { path: 'reset', lazy: page(() => import('@/features/auth/ResetPage')) },
          { path: 'r/:token', lazy: page(() => import('@/features/report/SharedReportPage')) },
        ],
      },
      {
        element: <RequireAuth />,
        children: [
          {
            path: 'app',
            element: <AppLayout />,
            children: [
              { index: true, lazy: page(() => import('@/features/dashboard/DashboardPage')) },
              { path: 'setup', lazy: page(() => import('@/features/setup/SetupPage')) },
              {
                path: 'interview/:id',
                lazy: page(() => import('@/features/interview/InterviewPage')),
              },
              { path: 'report/:id', lazy: page(() => import('@/features/report/ReportPage')) },
              { path: 'practice', lazy: page(() => import('@/features/practice/PracticePage')) },
              { path: 'history', lazy: page(() => import('@/features/history/HistoryPage')) },
              { path: 'settings', lazy: page(() => import('@/features/settings/SettingsPage')) },
            ],
          },
          {
            path: 'admin',
            element: <AppLayout />,
            children: [
              {
                element: <RequireAdmin />,
                children: [{ index: true, lazy: page(() => import('@/features/admin/AdminPage')) }],
              },
            ],
          },
        ],
      },
      {
        path: '*',
        element: <PublicLayout />,
        children: [{ path: '*', element: <NotFoundPage /> }],
      },
    ],
  },
])
