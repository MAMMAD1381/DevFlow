import { beforeEach, describe, expect, it, vi } from 'vitest'
import {
  ACCESS_KEY,
  ApiError,
  REFRESH_KEY,
  apiRequest,
  clearStoredSession,
  normalizeApiError,
  registerAuthHandlers,
  setStoredSession,
} from './api'
import type { TokenResponse } from '../types/api'

const sampleTokens: TokenResponse = {
  access_token: 'fresh-access-token',
  refresh_token: 'fresh-refresh-token',
  token_type: 'bearer',
  user: {
    id: 1,
    username: 'ali',
    email: 'ali@example.com',
    email_verified: true,
    role: 'user',
    phone: null,
    phone_verified: false,
    has_password: true,
    created_at: '2026-01-01T00:00:00Z',
  },
}

describe('normalizeApiError', () => {
  it('formats FastAPI 422 validation error arrays without body prefix', () => {
    const payload = {
      detail: [
        { loc: ['body', 'word'], msg: 'Field required', type: 'missing' },
        {
          loc: ['body', 'meaning'],
          msg: 'String should have at least 1 character',
          type: 'too_short',
        },
      ],
    }

    expect(normalizeApiError(payload, 'Fallback')).toBe(
      'word: Field required; meaning: String should have at least 1 character',
    )
  })

  it('extracts string detail or falls back cleanly', () => {
    expect(normalizeApiError({ detail: 'Invalid credentials' }, 'Fallback')).toBe(
      'Invalid credentials',
    )
    expect(normalizeApiError({ detail: { message: 'Conflict detected' } }, 'Fallback')).toBe(
      'Conflict detected',
    )
    expect(normalizeApiError({ detail: '   ' }, 'Fallback')).toBe('Fallback')
    expect(normalizeApiError(null, 'Fallback')).toBe('Fallback')
  })
})

describe('apiRequest and single-flight tryRefresh', () => {
  beforeEach(() => {
    clearStoredSession()
    vi.restoreAllMocks()
  })

  it('runs a single refresh request for concurrent 401 responses and retries', async () => {
    setStoredSession('expired-access', 'old-refresh', sampleTokens.user)

    const onSessionRefreshed = vi.fn()
    const unregister = registerAuthHandlers({ onSessionRefreshed })

    let wordCallCount = 0
    let refreshCallCount = 0

    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = typeof input === 'string' ? input : input instanceof Request ? input.url : ''
      if (url.endsWith('/auth/refresh')) {
        refreshCallCount += 1
        return new Response(JSON.stringify(sampleTokens), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        })
      }

      wordCallCount += 1
      const authHeader = new Headers(init?.headers).get('Authorization')
      if (authHeader === 'Bearer expired-access') {
        return new Response(JSON.stringify({ detail: 'Token expired' }), {
          status: 401,
          headers: { 'Content-Type': 'application/json' },
        })
      }

      return new Response(JSON.stringify({ items: [], total: 0, offset: 0, limit: 20 }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      })
    })

    const [resA, resB] = await Promise.all([
      apiRequest<{ total: number }>('/words'),
      apiRequest<{ total: number }>('/words'),
    ])

    unregister()

    expect(resA.total).toBe(0)
    expect(resB.total).toBe(0)
    expect(refreshCallCount).toBe(1)
    expect(wordCallCount).toBe(4)
    expect(onSessionRefreshed).toHaveBeenCalledWith(sampleTokens)
    expect(localStorage.getItem(ACCESS_KEY)).toBe('fresh-access-token')
    expect(localStorage.getItem(REFRESH_KEY)).toBe('fresh-refresh-token')
    expect(fetchMock).toHaveBeenCalled()
  })

  it('clears session and notifies auth handler when refresh fails with 401', async () => {
    setStoredSession('expired-access', 'revoked-refresh', sampleTokens.user)
    const onSessionCleared = vi.fn()
    const unregister = registerAuthHandlers({ onSessionCleared })

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = typeof input === 'string' ? input : ''
      if (url.endsWith('/auth/refresh')) {
        return new Response(JSON.stringify({ detail: 'Refresh token revoked' }), {
          status: 401,
          headers: { 'Content-Type': 'application/json' },
        })
      }
      return new Response(JSON.stringify({ detail: 'Unauthorized' }), {
        status: 401,
        headers: { 'Content-Type': 'application/json' },
      })
    })

    await expect(apiRequest('/words')).rejects.toBeInstanceOf(ApiError)
    unregister()

    expect(localStorage.getItem(ACCESS_KEY)).toBeNull()
    expect(localStorage.getItem(REFRESH_KEY)).toBeNull()
    expect(onSessionCleared).toHaveBeenCalledWith('Your session has expired. Please log in again.')
  })
})
