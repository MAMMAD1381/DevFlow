import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import NotificationBell from './NotificationBell'
import { AuthContext, type AuthContextValue } from '../context/useAuth'
import { connectWebSocket } from '../lib/ws'
import type { NotificationItem } from '../types/api'

function renderBell(overrides: Partial<AuthContextValue> = {}) {
  const value: AuthContextValue = {
    token: 'access-token',
    refreshToken: 'refresh-token',
    user: null,
    sessionMessage: null,
    notifications: [],
    login: vi.fn(),
    logout: vi.fn(),
    updateUser: vi.fn(),
    clearSessionMessage: vi.fn(),
    dismissNotification: vi.fn(),
    clearNotifications: vi.fn(),
    ...overrides,
  }

  return {
    ...render(
      <AuthContext.Provider value={value}>
        <NotificationBell />
      </AuthContext.Provider>,
    ),
    value,
  }
}

class MockWebSocket {
  static instances: MockWebSocket[] = []
  static CONNECTING = 0
  static OPEN = 1
  static CLOSING = 2
  static CLOSED = 3

  readonly url: string
  readyState = MockWebSocket.CONNECTING
  sentFrames: string[] = []
  onopen: ((ev: Event) => void) | null = null
  onmessage: ((ev: MessageEvent<string>) => void) | null = null
  onclose: ((ev: CloseEvent) => void) | null = null
  onerror: ((ev: Event) => void) | null = null

  constructor(url: string) {
    this.url = url
    MockWebSocket.instances.push(this)
  }

  send(data: string) {
    this.sentFrames.push(data)
  }

  close(code = 1000) {
    this.readyState = MockWebSocket.CLOSED
    this.onclose?.({ code } as CloseEvent)
  }
}

describe('NotificationBell', () => {
  it('toggles popover, closes on Escape and outside click, and handles empty state', async () => {
    const user = userEvent.setup()
    renderBell()

    const bell = screen.getByRole('button', { name: 'Notifications' })
    expect(bell).toHaveAttribute('aria-expanded', 'false')

    await user.click(bell)
    expect(bell).toHaveAttribute('aria-expanded', 'true')
    expect(screen.getByText('No new notifications.')).toBeInTheDocument()

    await user.keyboard('{Escape}')
    expect(bell).toHaveAttribute('aria-expanded', 'false')

    await user.click(bell)
    expect(bell).toHaveAttribute('aria-expanded', 'true')
    await user.click(document.body)
    expect(bell).toHaveAttribute('aria-expanded', 'false')
  })

  it('displays unread count and calls dismissNotification and clearNotifications', async () => {
    const user = userEvent.setup()
    const items: NotificationItem[] = [
      { id: 'n-1', type: 'welcome_email', message: 'Welcome, ali!', receivedAt: '10:00 AM' },
      { id: 'n-2', type: 'login_email', message: 'ali logged in.', receivedAt: '10:05 AM' },
    ]
    const dismissNotification = vi.fn()
    const clearNotifications = vi.fn()

    renderBell({ notifications: items, dismissNotification, clearNotifications })

    expect(screen.getByText('2')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Notifications' }))
    expect(screen.getByText('Welcome, ali!')).toBeInTheDocument()
    expect(screen.getByText('ali logged in.')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Dismiss notification: Welcome, ali!' }))
    expect(dismissNotification).toHaveBeenCalledWith('n-1')

    await user.click(screen.getByRole('button', { name: 'Clear all' }))
    expect(clearNotifications).toHaveBeenCalledTimes(1)
  })
})

describe('connectWebSocket', () => {
  const OriginalWebSocket = globalThis.WebSocket

  afterEach(() => {
    MockWebSocket.instances = []
    globalThis.WebSocket = OriginalWebSocket
  })

  it('sends auth frame, replies to ping with pong, and refreshes on close 4001', async () => {
    globalThis.WebSocket = MockWebSocket as unknown as typeof WebSocket

    let currentToken = 'initial-token'
    const onMessage = vi.fn()
    const onRefreshToken = vi.fn(async () => {
      currentToken = 'refreshed-token'
      return currentToken
    })

    const conn = connectWebSocket({
      getToken: () => currentToken,
      onRefreshToken,
      onMessage,
    })

    expect(MockWebSocket.instances).toHaveLength(1)
    const firstSocket = MockWebSocket.instances[0]!
    expect(firstSocket.url).toMatch(/\/ws\/notifications$/)

    firstSocket.readyState = MockWebSocket.OPEN
    firstSocket.onopen?.(new Event('open'))
    expect(firstSocket.sentFrames).toEqual([
      JSON.stringify({ type: 'auth', token: 'initial-token' }),
    ])

    firstSocket.onmessage?.({ data: JSON.stringify({ type: 'ping' }) } as MessageEvent<string>)
    expect(firstSocket.sentFrames[1]).toBe(JSON.stringify({ type: 'pong' }))

    firstSocket.onmessage?.({
      data: JSON.stringify({ type: 'welcome_email', message: 'Welcome, ali!' }),
    } as MessageEvent<string>)
    expect(onMessage).toHaveBeenCalledWith({ type: 'welcome_email', message: 'Welcome, ali!' })

    firstSocket.onclose?.({ code: 4001 } as CloseEvent)
    await vi.waitFor(() => expect(MockWebSocket.instances).toHaveLength(2))

    const secondSocket = MockWebSocket.instances[1]!
    secondSocket.readyState = MockWebSocket.OPEN
    secondSocket.onopen?.(new Event('open'))
    expect(onRefreshToken).toHaveBeenCalledTimes(1)
    expect(secondSocket.sentFrames).toEqual([
      JSON.stringify({ type: 'auth', token: 'refreshed-token' }),
    ])

    conn.disconnect()
  })
})
