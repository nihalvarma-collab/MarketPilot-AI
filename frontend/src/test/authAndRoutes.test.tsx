import { describe, expect, it, vi, beforeEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { AuthProvider } from '../app/AuthContext'
import { ToastProvider } from '../app/ToastContext'
import { AppRoutes } from '../routes/AppRoutes'
import * as api from '../services/api'
import * as apiClientMod from '../services/apiClient'

const mockMe = {
  user: {
    id: 'u-1',
    email: 'owner@example.com',
    full_name: 'Alex Owner',
    is_active: true,
  },
  memberships: [
    {
      organization_id: 'org-1',
      name: 'Northstar Org',
      slug: 'northstar-org',
      role: 'owner' as const,
      workspaces: [
        {
          id: 'ws-1',
          name: 'BrewNest Demo',
          workspace_mode: 'demo',
          kill_switch_active: false,
        },
        {
          id: 'ws-2',
          name: 'Second Demo WS',
          workspace_mode: 'demo',
          kill_switch_active: true,
        },
      ],
    },
  ],
}

function renderApp(initialEntries: string[] = ['/']) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return render(
    <QueryClientProvider client={qc}>
      <ToastProvider>
        <AuthProvider>
          <MemoryRouter initialEntries={initialEntries}>
            <AppRoutes />
          </MemoryRouter>
        </AuthProvider>
      </ToastProvider>
    </QueryClientProvider>,
  )
}

describe('Auth, protected routes, workspace selection, and logout', () => {
  beforeEach(() => {
    window.localStorage.clear()
    vi.restoreAllMocks()
    vi.spyOn(apiClientMod, 'refreshAccessToken').mockResolvedValue(null)
    vi.spyOn(api.infraApi, 'health').mockResolvedValue({
      status: 'ok',
      app_name: 'MarketPilot AI',
      demo_mode: true,
      llm_provider: 'mock',
    })
    vi.spyOn(api.campaignsApi, 'list').mockResolvedValue([])
    vi.spyOn(api.workflowsApi, 'list').mockResolvedValue([])
    vi.spyOn(api.approvalsApi, 'listPending').mockResolvedValue([])
    vi.spyOn(api.auditApi, 'list').mockResolvedValue([])
  })

  it('redirects unauthenticated users from protected dashboard to /login', async () => {
    renderApp(['/'])
    expect(await screen.findByText('Sign in to your account')).toBeInTheDocument()
    expect(screen.getByText(/Demo Mode/i)).toBeInTheDocument()
  })

  it('logs in, switches workspace, and signs out cleanly', async () => {
    const user = userEvent.setup()
    const loginSpy = vi.spyOn(api.authApi, 'login').mockResolvedValue({
      user: mockMe.user,
      token: { access_token: 'jwt-in-mem', token_type: 'bearer', expires_in: 900 },
      organization_id: 'org-1',
      workspace_id: 'ws-1',
    })
    vi.spyOn(api.authApi, 'me').mockResolvedValue(mockMe)
    const logoutSpy = vi.spyOn(api.authApi, 'logout').mockResolvedValue()

    renderApp(['/login'])
    await screen.findByText('Sign in to your account')

    await user.type(screen.getByLabelText('Email address'), 'owner@example.com')
    await user.type(screen.getByLabelText('Password'), 'StrongPassword123!')
    await user.click(screen.getByRole('button', { name: 'Sign In' }))

    await waitFor(() => {
      expect(loginSpy).toHaveBeenCalledWith({
        email: 'owner@example.com',
        password: 'StrongPassword123!',
      })
    })
    expect(await screen.findByRole('heading', { name: 'Dashboard' })).toBeInTheDocument()
    expect(apiClientMod.getAccessToken()).toBe('jwt-in-mem')
    expect(window.localStorage.getItem('mp_refresh_token')).toBeNull()

    // Switch active workspace via sidebar select
    const wsSelect = screen.getByLabelText('Active Workspace')
    await user.selectOptions(wsSelect, 'ws-2')
    expect(await screen.findByText('Kill Switch Active')).toBeInTheDocument()

    // Logout clears access token & redirects to /login
    await user.click(screen.getByRole('button', { name: /Sign Out/i }))
    await waitFor(() => expect(logoutSpy).toHaveBeenCalledTimes(1))
    expect(await screen.findByText('Sign in to your account')).toBeInTheDocument()
    expect(apiClientMod.getAccessToken()).toBeNull()
  })
})
