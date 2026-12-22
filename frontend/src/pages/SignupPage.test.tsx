import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { AuthContext, type AuthContextValue } from '../context/useAuth'
import type { TokenResponse } from '../types/api'
import SignupPage from './SignupPage'

const sampleTokens: TokenResponse = {
  access_token: 'access-1',
  refresh_token: 'refresh-1',
  token_type: 'bearer',
  user: {
    id: 10,
    username: 'sara',
    email: 'sara@example.com',
    email_verified: true,
    phone: null,
    phone_verified: false,
    has_password: true,
    role: 'user',
    created_at: '2026-01-01T00:00:00Z',
  },
}

function renderSignup(login = vi.fn()) {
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

  return render(
    <AuthContext.Provider value={authValue}>
      <MemoryRouter initialEntries={['/signup']}>
        <Routes>
          <Route path="/signup" element={<SignupPage />} />
          <Route path="/words" element={<div>Words Home</div>} />
        </Routes>
      </MemoryRouter>
    </AuthContext.Provider>,
  )
}

describe('SignupPage', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })

  it('completes 2-step email OTP signup and displays Google sign-in link', async () => {
    const user = userEvent.setup()
    const login = vi.fn()

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = typeof input === 'string' ? input : ''
      const method = init?.method ?? 'GET'

      if (url.endsWith('/api/v1/auth/signup') && method === 'POST') {
        expect(JSON.parse(String(init?.body))).toEqual({
          username: 'sara',
          email: 'sara@example.com',
          password: 'strongpassword123',
          phone: null,
        })
        return new Response(
          JSON.stringify({
            message: 'Verification code sent to your email.',
            email: 'sara@example.com',
            expires_in: 600,
            resend_after: 60,
          }),
          { status: 202, headers: { 'Content-Type': 'application/json' } },
        )
      }

      if (url.endsWith('/api/v1/auth/signup/verify') && method === 'POST') {
        expect(JSON.parse(String(init?.body))).toEqual({
          email: 'sara@example.com',
          code: '123456',
        })
        return new Response(JSON.stringify(sampleTokens), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        })
      }

      return new Response('Not found', { status: 404 })
    })

    renderSignup(login)

    const googleLink = screen.getByRole('link', { name: 'Continue with Google' })
    expect(googleLink).toHaveAttribute(
      'href',
      expect.stringMatching(/\/api\/v1\/auth\/google\/login$/),
    )

    await user.type(screen.getByLabelText('Username'), 'sara')
    await user.type(screen.getByLabelText('Email'), 'sara@example.com')
    await user.type(screen.getByLabelText('Password'), 'strongpassword123')
    await user.click(screen.getByRole('button', { name: 'Create account' }))

    expect(await screen.findByRole('heading', { name: 'Verify your email' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Resend code in/i })).toBeDisabled()

    await user.type(screen.getByLabelText('Verification code'), '123456')
    await user.click(screen.getByRole('button', { name: 'Verify email' }))

    expect(await screen.findByText('Words Home')).toBeInTheDocument()
    expect(login).toHaveBeenCalledWith('access-1', 'refresh-1', sampleTokens.user)
  })
})
