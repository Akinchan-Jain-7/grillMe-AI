import './index.css'

import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { RouterProvider } from 'react-router'

import { Providers } from './app/providers'
import { applyTheme, getTheme } from './lib/theme'
import { refreshAccessToken } from './lib/api'
import { getAccessToken, getRefreshToken } from './lib/auth'
import { router } from './app/router'

applyTheme(getTheme()) // before the first paint, so there's no flash of the wrong theme

const root = document.getElementById('root')
if (!root) throw new Error('#root element missing from index.html')

// After a page reload the access token (memory only) is gone but the refresh token isn't:
// get a fresh access token first so the first screen doesn't fire a burst of 401s.
if (!getAccessToken() && getRefreshToken()) await refreshAccessToken()

createRoot(root).render(
  <StrictMode>
    <Providers>
      <RouterProvider router={router} />
    </Providers>
  </StrictMode>,
)
