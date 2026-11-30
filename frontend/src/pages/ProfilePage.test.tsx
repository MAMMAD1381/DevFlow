import { render, screen } from '@testing-library/react'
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
  role: 'user',
  phone: '09123456789',
  created_at: '2026-01-01T00:00:00Z',
}

function TestHarness() {
  const [token, setToken] = useState<string | null>('access-token')
  const [user, setUser] = useState<UserResponse | null>(baseUser)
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
})
