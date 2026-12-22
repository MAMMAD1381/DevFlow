import { render, screen, waitFor } from '@testing-library/react'
import { StrictMode } from 'react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { AuthContext, type AuthContextValue } from '../context/useAuth'
import type { TokenResponse } from '../types/api'
import OAuthCallbackPage from './OAuthCallbackPage'

const sampleTokens: TokenResponse = {
  access_token: 'oauth-access',
  refresh_token: 'oauth-refresh',
  token_type: 'bearer',
  user: {
    id: 5,
    username: 'google_user',
    email: 'google@example.com',
    email_verified: true,
    phone: null,
    phone_verified: false,
    has_password: false,
    role: 'user',
    created_at: '2026-01-01T00:00:00Z',
  },
}

function renderCallback(initialEntry: string, login = vi.fn(), strict = false) {
  const authValue: AuthContextValue = {
    token: null,
    refreshToken: null,
    user: null,
    sessionMessage: null,
    notifications: [],
    login,
    logout: vi.fn(),
    updateUser: vi.fn(),
    clearSessionMessage: vi.fn(),
    dismissNotification: vi.fn(),
    clearNotifications: vi.fn(),
  }

  const tree = (
    <AuthContext.Provider value={authValue}>
      <MemoryRouter initialEntries={[initialEntry]}>
        <Routes>
          <Route path="/auth/callback" element={<OAuthCallbackPage />} />
          <Route path="/words" element={<div>Words Dashboard</div>} />
          <Route path="/login" element={<div>Login Page</div>} />
        </Routes>
      </MemoryRouter>
    </AuthContext.Provider>
  )

  return render(strict ? <StrictMode>{tree}</StrictMode> : tree)
}

describe('OAuthCallbackPage', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })

  it('exchanges the one-time code once even in StrictMode and navigates to /words', async () => {
    const login = vi.fn()
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = typeof input === 'string' ? input : ''
      if (url.endsWith('/api/v1/auth/google/exchange') && init?.method === 'POST') {
        expect(JSON.parse(String(init.body))).toEqual({ code: 'one-time-code' })
        return new Response(JSON.stringify(sampleTokens), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        })
      }
      return new Response('Not found', { status: 404 })
    })

    renderCallback('/auth/callback?code=one-time-code', login, true)

    expect(await screen.findByText('Words Dashboard')).toBeInTheDocument()
    await waitFor(() => {
      expect(login).toHaveBeenCalledWith('oauth-access', 'oauth-refresh', sampleTokens.user)
    })
    expect(fetchSpy).toHaveBeenCalledTimes(1)
  })

  it('shows an error when the callback code is missing', async () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch')
    renderCallback('/auth/callback')

    expect(await screen.findByRole('alert')).toHaveTextContent('Missing sign-in verification code')
    expect(screen.getByRole('link', { name: 'Back to log in' })).toBeInTheDocument()
    expect(fetchSpy).not.toHaveBeenCalled()
  })

  it('shows an error when exchange fails', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(JSON.stringify({ detail: 'invalid or expired OAuth exchange code' }), {
        status: 401,
        headers: { 'Content-Type': 'application/json' },
      }),
    )

    renderCallback('/auth/callback?code=expired-code')

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'invalid or expired OAuth exchange code',
    )
  })
})
