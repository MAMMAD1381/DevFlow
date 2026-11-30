import { runtimeEnv } from '../config/env'
import type { TokenResponse, UserResponse, ValidationErrorItem } from '../types/api'

const API_PREFIX = '/api/v1'
export const ACCESS_KEY = 'access_token'
export const REFRESH_KEY = 'refresh_token'
export const USER_KEY = 'user'

export interface AuthSyncHandlers {
  onSessionRefreshed?: (tokens: TokenResponse) => void
  onSessionCleared?: (reason?: string | null) => void
}

let authHandlers: AuthSyncHandlers = {}

export function registerAuthHandlers(handlers: AuthSyncHandlers): () => void {
  authHandlers = handlers
  return () => {
    authHandlers = {}
  }
}

export class ApiError extends Error {
  readonly status: number
  readonly detail: unknown

  constructor(status: number, message: string, detail?: unknown) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.detail = detail
  }
}

export function getAccessToken(): string | null {
  return localStorage.getItem(ACCESS_KEY)
}

export function getRefreshToken(): string | null {
  return localStorage.getItem(REFRESH_KEY)
}

export function getStoredUser(): UserResponse | null {
  const raw = localStorage.getItem(USER_KEY)
  if (!raw) return null
  try {
    return JSON.parse(raw) as UserResponse
  } catch {
    return null
  }
}

export function setStoredTokens(access?: string | null, refresh?: string | null): void {
  if (access) localStorage.setItem(ACCESS_KEY, access)
  if (refresh) localStorage.setItem(REFRESH_KEY, refresh)
}

export function setStoredUser(user: UserResponse | null): void {
  if (user) {
    localStorage.setItem(USER_KEY, JSON.stringify(user))
  } else {
    localStorage.removeItem(USER_KEY)
  }
}

export function setStoredSession(
  access: string,
  refresh?: string | null,
  user?: UserResponse | null,
): void {
  localStorage.setItem(ACCESS_KEY, access)
  if (refresh) localStorage.setItem(REFRESH_KEY, refresh)
  if (user !== undefined) setStoredUser(user)
}

export function clearStoredSession(): void {
  localStorage.removeItem(ACCESS_KEY)
  localStorage.removeItem(REFRESH_KEY)
  localStorage.removeItem(USER_KEY)
}

function formatValidationItem(item: Partial<ValidationErrorItem>): string {
  const msg = typeof item.msg === 'string' && item.msg.trim() ? item.msg.trim() : ''
  if (!Array.isArray(item.loc) || item.loc.length === 0) {
    return msg || JSON.stringify(item)
  }
  const fields = item.loc.filter(
    (part): part is string | number => part !== 'body' && part !== 'query' && part !== 'path',
  )
  const label = fields.join('.')
  if (label && msg) return `${label}: ${msg}`
  return msg || label || JSON.stringify(item)
}

export function normalizeApiError(payload: unknown, fallback: string): string {
  const detail =
    typeof payload === 'object' && payload !== null && 'detail' in payload
      ? (payload as { detail?: unknown }).detail
      : payload

  if (Array.isArray(detail)) {
    const msgs = detail
      .map((item) =>
        typeof item === 'object' && item !== null
          ? formatValidationItem(item as Partial<ValidationErrorItem>)
          : String(item),
      )
      .filter((m) => m.trim() !== '')
    return msgs.length > 0 ? msgs.join('; ') : fallback
  }

  if (typeof detail === 'object' && detail !== null) {
    if ('message' in detail && typeof (detail as { message?: unknown }).message === 'string') {
      const msg = (detail as { message: string }).message.trim()
      if (msg) return msg
    }
    return JSON.stringify(detail)
  }

  if (typeof detail === 'string' && detail.trim() !== '') {
    return detail
  }

  return fallback
}

export function getErrorMessage(err: unknown, fallback: string): string {
  if (err instanceof Error && err.message.trim() !== '') {
    return err.message
  }
  return fallback
}

async function parseResponseBody(res: Response): Promise<unknown> {
  const text = await res.text()
  if (!text) return undefined
  try {
    return JSON.parse(text) as unknown
  } catch {
    return text
  }
}

let refreshPromise: Promise<string | null> | null = null

export async function tryRefresh(): Promise<string | null> {
  const rt = getRefreshToken()
  if (!rt) {
    clearStoredSession()
    authHandlers.onSessionCleared?.('Your session has expired. Please log in again.')
    return null
  }
  if (refreshPromise) return refreshPromise

  refreshPromise = (async () => {
    try {
      const res = await fetch(`${runtimeEnv.apiBase}${API_PREFIX}/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: rt }),
      })

      if (res.status === 401 || res.status === 403) {
        clearStoredSession()
        authHandlers.onSessionCleared?.('Your session has expired. Please log in again.')
        return null
      }

      if (!res.ok) {
        return null
      }

      const data = (await parseResponseBody(res)) as TokenResponse | undefined
      if (!data || typeof data.access_token !== 'string') {
        clearStoredSession()
        authHandlers.onSessionCleared?.('Your session has expired. Please log in again.')
        return null
      }

      setStoredSession(data.access_token, data.refresh_token, data.user)
      authHandlers.onSessionRefreshed?.(data)
      return data.access_token
    } catch {
      return null
    } finally {
      refreshPromise = null
    }
  })()

  return refreshPromise
}

export interface ApiRequestOptions extends Omit<RequestInit, 'body'> {
  body?: BodyInit | null
  json?: unknown
  skipAuthRefresh?: boolean
}

export async function apiRequest<T = void>(
  path: string,
  options: ApiRequestOptions = {},
): Promise<T> {
  const { json, body, headers, skipAuthRefresh = false, ...rest } = options

  const buildInit = (): RequestInit => {
    const token = getAccessToken()
    const mergedHeaders = new Headers(headers)
    if (token && !mergedHeaders.has('Authorization')) {
      mergedHeaders.set('Authorization', `Bearer ${token}`)
    }
    if (json !== undefined && !mergedHeaders.has('Content-Type')) {
      mergedHeaders.set('Content-Type', 'application/json')
    }
    return {
      ...rest,
      headers: mergedHeaders,
      body: json !== undefined ? JSON.stringify(json) : body,
    }
  }

  let res = await fetch(`${runtimeEnv.apiBase}${API_PREFIX}${path}`, buildInit())

  if (res.status === 401 && !skipAuthRefresh && !path.startsWith('/auth/')) {
    const newAccess = await tryRefresh()
    if (newAccess) {
      res = await fetch(`${runtimeEnv.apiBase}${API_PREFIX}${path}`, buildInit())
    } else {
      throw new ApiError(401, 'Your session has expired. Please log in again.')
    }
  }

  const parsed = await parseResponseBody(res)

  if (!res.ok) {
    const fallback = `Request failed (${res.status})`
    const message = normalizeApiError(parsed, fallback)
    throw new ApiError(res.status, message, parsed)
  }

  if (res.status === 204 || parsed === undefined) {
    return undefined as T
  }

  return parsed as T
}
