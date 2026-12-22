import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useCallback, useState } from 'react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import Navbar from '../components/Navbar'
import { AuthContext } from '../context/useAuth'
import type { UserResponse } from '../types/api'
import ProfilePage from './ProfilePage'

const baseUser: UserResponse = {
  id: 1,
  username: 'ali',
  email: 'ali@example.com',
  email_verified: true,
  role: 'user',
  phone: '09123456789',
  phone_verified: false,
  has_password: true,
  created_at: '2026-01-01T00:00:00Z',
}

function TestHarness({ initialUser = baseUser }: { initialUser?: UserResponse }) {
  const [token, setToken] = useState<string | null>('access-token')
  const [user, setUser] = useState<UserResponse | null>(initialUser)
  const [sessionMessage, setSessionMessage] = useState<string | null>(null)

  const logout = useCallback((msg: string | null = null) => {
    setToken(null)
    setUser(null)
    setSessionMessage(msg)
  }, [])

  const updateUser = useCallback((next: UserResponse | null) => {
    setUser(next)
  }, [])

  const clearSessionMessage = useCallback(() => {
    setSessionMessage(null)
  }, [])

  return (
    <AuthContext.Provider
      value={{
        token,
        refreshToken: 'refresh-token',
        user,
        sessionMessage,
        notifications: [],
        login: vi.fn(),
        logout,
        updateUser,
        clearSessionMessage,
        dismissNotification: vi.fn(),
        clearNotifications: vi.fn(),
      }}
    >
      <MemoryRouter initialEntries={['/profile']}>
        <Navbar />
        <div data-testid="navbar-username">{user?.username ?? ''}</div>
        <Routes>
          <Route path="/profile" element={<ProfilePage />} />
          <Route
            path="/login"
            element={<div>Login Screen {sessionMessage ? `- ${sessionMessage}` : ''}</div>}
          />
        </Routes>
      </MemoryRouter>
    </AuthContext.Provider>
  )
}

describe('ProfilePage', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
    localStorage.setItem('access_token', 'access-token')
  })

  it('updates username and clears optional phone to null while syncing AuthContext', async () => {
    const user = userEvent.setup()
    let currentProfile = { ...baseUser }

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = typeof input === 'string' ? input : ''
      const method = init?.method ?? 'GET'

      if (url.endsWith('/api/v1/users/me') && method === 'GET') {
        return new Response(JSON.stringify(currentProfile), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        })
      }

      if (url.endsWith('/api/v1/users/me') && method === 'PATCH') {
        const body = JSON.parse(String(init?.body)) as {
          username?: string
          phone?: string | null
          password?: string
        }
        expect(body).toEqual({
          username: 'ali_updated',
          phone: null,
        })
        currentProfile = {
          ...currentProfile,
          username: body.username ?? currentProfile.username,
          phone: body.phone ?? null,
        }
        return new Response(JSON.stringify(currentProfile), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        })
      }

      return new Response('Not found', { status: 404 })
    })

    render(<TestHarness />)

    expect(await screen.findByDisplayValue('ali')).toBeInTheDocument()
    expect(screen.getByText('Verified')).toBeInTheDocument()
    expect(screen.getByText('Unverified')).toBeInTheDocument()

    const usernameInput = screen.getByLabelText('Username')
    await user.clear(usernameInput)
    await user.type(usernameInput, 'ali_updated')
    await user.click(screen.getByRole('button', { name: 'Clear phone' }))
    await user.click(screen.getByRole('button', { name: 'Save changes' }))

    expect(await screen.findByText('Profile updated.')).toBeInTheDocument()
    expect(screen.getByTestId('navbar-username')).toHaveTextContent('ali_updated')
    expect(screen.getByText('Not set')).toBeInTheDocument()
  })

  it('signs out cleanly to /login when updating password', async () => {
    const user = userEvent.setup()

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = typeof input === 'string' ? input : ''
      const method = init?.method ?? 'GET'

      if (url.endsWith('/api/v1/users/me') && method === 'GET') {
        return new Response(JSON.stringify(baseUser), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        })
      }

      if (url.endsWith('/api/v1/users/me') && method === 'PATCH') {
        return new Response(JSON.stringify(baseUser), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        })
      }

      return new Response('Not found', { status: 404 })
    })

    render(<TestHarness />)

    expect(await screen.findByLabelText('New password (optional)')).toBeInTheDocument()
    await user.type(screen.getByLabelText('New password (optional)'), 'newsecret123')
    await user.click(screen.getByRole('button', { name: 'Save changes' }))

    expect(
      await screen.findByText(
        'Login Screen - Password updated. Please log in with your new password.',
      ),
    ).toBeInTheDocument()
  })

  it('supports changing email via OTP modal', async () => {
    const user = userEvent.setup()
    const updatedUser: UserResponse = {
      ...baseUser,
      email: 'ali.new@example.com',
      email_verified: true,
    }

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = typeof input === 'string' ? input : ''
      const method = init?.method ?? 'GET'

      if (url.endsWith('/api/v1/users/me') && method === 'GET') {
        return new Response(JSON.stringify(baseUser), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        })
      }
      if (url.endsWith('/api/v1/users/me/email/send-otp') && method === 'POST') {
        expect(JSON.parse(String(init?.body))).toEqual({ new_email: 'ali.new@example.com' })
        return new Response(
          JSON.stringify({
            message: 'Verification code sent.',
            expires_in: 600,
            resend_after: 60,
          }),
          { status: 202, headers: { 'Content-Type': 'application/json' } },
        )
      }
      if (url.endsWith('/api/v1/users/me/email/verify') && method === 'POST') {
        expect(JSON.parse(String(init?.body))).toEqual({ code: '654321' })
        return new Response(JSON.stringify(updatedUser), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        })
      }

      return new Response('Not found', { status: 404 })
    })

    render(<TestHarness />)
    await screen.findByDisplayValue('ali')

    await user.click(screen.getByRole('button', { name: 'Change email' }))
    const dialog = screen.getByRole('dialog', { name: 'Change email address' })
    await user.type(within(dialog).getByLabelText('New email'), 'ali.new@example.com')
    await user.click(within(dialog).getByRole('button', { name: 'Send verification code' }))

    await user.type(await within(dialog).findByLabelText('Verification code'), '654321')
    await user.click(within(dialog).getByRole('button', { name: 'Verify email' }))

    expect(await screen.findByText('Email updated and verified.')).toBeInTheDocument()
    expect(screen.getByText('ali.new@example.com')).toBeInTheDocument()
  })

  it('supports verifying optional phone via SMS OTP modal', async () => {
    const user = userEvent.setup()
    const verifiedUser: UserResponse = {
      ...baseUser,
      phone: '09123456789',
      phone_verified: true,
    }

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = typeof input === 'string' ? input : ''
      const method = init?.method ?? 'GET'

      if (url.endsWith('/api/v1/users/me') && method === 'GET') {
        return new Response(JSON.stringify(baseUser), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        })
      }
      if (url.endsWith('/api/v1/users/me/phone/send-otp') && method === 'POST') {
        expect(JSON.parse(String(init?.body))).toEqual({ phone: '09123456789' })
        return new Response(
          JSON.stringify({
            message: 'SMS code sent.',
            expires_in: 300,
            resend_after: 60,
          }),
          { status: 202, headers: { 'Content-Type': 'application/json' } },
        )
      }
      if (url.endsWith('/api/v1/users/me/phone/verify') && method === 'POST') {
        expect(JSON.parse(String(init?.body))).toEqual({ code: '112233' })
        return new Response(JSON.stringify(verifiedUser), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        })
      }

      return new Response('Not found', { status: 404 })
    })

    render(<TestHarness />)
    await screen.findByDisplayValue('ali')

    await user.click(screen.getByRole('button', { name: 'Verify phone' }))
    const dialog = screen.getByRole('dialog', { name: 'Verify phone number' })
    await user.click(within(dialog).getByRole('button', { name: 'Send SMS code' }))

    await user.type(await within(dialog).findByLabelText('SMS verification code'), '112233')
    await user.click(within(dialog).getByRole('button', { name: 'Verify phone' }))

    expect(await screen.findByText('Phone number verified.')).toBeInTheDocument()
    expect(screen.getAllByText('Verified')).toHaveLength(2)
  })

  it('shows Set password flow for Google-only passwordless accounts', async () => {
    const user = userEvent.setup()
    const googleUser: UserResponse = {
      ...baseUser,
      has_password: false,
      phone: null,
      phone_verified: false,
    }

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = typeof input === 'string' ? input : ''
      const method = init?.method ?? 'GET'
      if (url.endsWith('/api/v1/users/me') && (method === 'GET' || method === 'PATCH')) {
        return new Response(JSON.stringify({ ...googleUser, has_password: method === 'PATCH' }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        })
      }
      return new Response('Not found', { status: 404 })
    })

    render(<TestHarness initialUser={googleUser} />)

    const pwdInput = await screen.findByLabelText('Set password (optional)')
    expect(screen.getByText(/You currently sign in with Google/i)).toBeInTheDocument()
    await user.type(pwdInput, 'localpass123')
    await user.click(screen.getByRole('button', { name: 'Save changes' }))

    expect(
      await screen.findByText(
        'Login Screen - Password set. You can now log in with email and password.',
      ),
    ).toBeInTheDocument()
  })
})
