import { runtimeEnv } from '../config/env'
import type { ApiErrorBody, TokenResponse } from '../types/api'

const API_PREFIX = '/api/v1'
const ACCESS_KEY = 'access_token'
const REFRESH_KEY = 'refresh_token'
const USER_KEY = 'user'

export function getAccessToken(): string | null {
  return localStorage.getItem(ACCESS_KEY)
}

export function getRefreshToken(): string | null {
  return localStorage.getItem(REFRESH_KEY)
}

export function setTokens(access?: string | null, refresh?: string | null): void {
  if (access) localStorage.setItem(ACCESS_KEY, access)
  if (refresh) localStorage.setItem(REFRESH_KEY, refresh)
}

export function clearTokens(): void {
  localStorage.removeItem(ACCESS_KEY)
  localStorage.removeItem(REFRESH_KEY)
  localStorage.removeItem(USER_KEY)
}

export function getAuthToken(): string | null {
  return getAccessToken()
}

function authHeaders(): Record<string, string> {
  const token = getAccessToken()
  return token ? { Authorization: `Bearer ${token}` } : {}
}

export function normalizeApiError(detail: ApiErrorBody['detail'], fallback: string): string {
  if (Array.isArray(detail)) {
    const msgs = detail.map((item) => item.msg || JSON.stringify(item))
    return msgs.length > 0 ? msgs.join(', ') : fallback
  }
  if (typeof detail === 'object' && detail !== null) {
    return JSON.stringify(detail)
  }
  if (typeof detail === 'string' && detail.trim() !== '') {
    return detail
  }
  return fallback
}

let refreshPromise: Promise<string | null> | null = null

async function tryRefresh(): Promise<string | null> {
  const rt = getRefreshToken()
  if (!rt) return null
  if (refreshPromise) return refreshPromise

  refreshPromise = (async () => {
    try {
      const res = await fetch(`${runtimeEnv.apiBase}${API_PREFIX}/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: rt }),
      })
      if (!res.ok) throw new Error('Refresh failed')
      const data = (await res.json()) as TokenResponse
      setTokens(data.access_token, data.refresh_token)
      return data.access_token
    } catch {
      clearTokens()
      return null
    } finally {
      refreshPromise = null
    }
  })()

  return refreshPromise
}

export async function apiRequest(path: string, options: RequestInit = {}): Promise<Response> {
  const buildInit = (): RequestInit => ({
    ...options,
    headers: {
      ...authHeaders(),
      ...(options.headers as Record<string, string> | undefined),
    },
  })

  let res = await fetch(`${runtimeEnv.apiBase}${API_PREFIX}${path}`, buildInit())

  if (res.status === 401 && !path.startsWith('/auth/')) {
    const newAccess = await tryRefresh()
    if (newAccess) {
      res = await fetch(`${runtimeEnv.apiBase}${API_PREFIX}${path}`, buildInit())
    } else {
      window.location.pathname = '/login'
      throw new Error('Session expired')
    }
  }

  return res
}
