import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { AuthContext, type AuthContextValue } from '../context/useAuth'
import LoginPage from './LoginPage'

function renderLogin() {
  const authValue: AuthContextValue = {
    token: null,
    refreshToken: null,
    user: null,
    sessionMessage: null,
    notifications: [],
    login: vi.fn(),
    logout: vi.fn(),
    updateUser: vi.fn(),
    clearSessionMessage: vi.fn(),
    dismissNotification: vi.fn(),
    clearNotifications: vi.fn(),
  }

  return render(
    <AuthContext.Provider value={authValue}>
      <MemoryRouter initialEntries={['/login']}>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/words" element={<div>Words Home</div>} />
        </Routes>
      </MemoryRouter>
    </AuthContext.Provider>,
  )
}

describe('LoginPage', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })

  it('supports forgot and reset password flow and shows Google sign-in link', async () => {
    const user = userEvent.setup()

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = typeof input === 'string' ? input : ''
      const method = init?.method ?? 'GET'

      if (url.endsWith('/api/v1/auth/password/forgot') && method === 'POST') {
        expect(JSON.parse(String(init?.body))).toEqual({ email: 'ali@example.com' })
        return new Response(
          JSON.stringify({
            message: 'If an account exists for that email, a reset code has been sent.',
            expires_in: 600,
            resend_after: 60,
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        )
      }

      if (url.endsWith('/api/v1/auth/password/reset') && method === 'POST') {
        expect(JSON.parse(String(init?.body))).toEqual({
          email: 'ali@example.com',
          code: '987654',
          new_password: 'newpassword123',
        })
        return new Response(null, { status: 204 })
      }

      return new Response('Not found', { status: 404 })
    })

    renderLogin()

    expect(screen.getByRole('link', { name: 'Continue with Google' })).toHaveAttribute(
      'href',
      expect.stringMatching(/\/api\/v1\/auth\/google\/login$/),
    )

    await user.type(screen.getByLabelText('Email'), 'ali@example.com')
    await user.click(screen.getByRole('button', { name: 'Forgot password?' }))

    expect(await screen.findByRole('heading', { name: 'Reset your password' })).toBeInTheDocument()
    expect(screen.getByLabelText('Email')).toHaveValue('ali@example.com')
    await user.click(screen.getByRole('button', { name: 'Send reset code' }))

    expect(await screen.findByRole('heading', { name: 'Set a new password' })).toBeInTheDocument()
    await user.type(screen.getByLabelText('Reset code'), '987654')
    await user.type(screen.getByLabelText('New password'), 'newpassword123')
    await user.click(screen.getByRole('button', { name: 'Reset password' }))

    expect(
      await screen.findByText(
        'Password reset successfully. You can now log in with your new password.',
      ),
    ).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Log in to DevFlow' })).toBeInTheDocument()
  })
})
