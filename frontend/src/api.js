const API_BASE = import.meta.env.VITE_API_BASE || ''
const WS_URL = import.meta.env.VITE_WS_URL || 'ws://localhost:8000'

const ACCESS_KEY = 'access_token'
const REFRESH_KEY = 'refresh_token'

export function getAccessToken() {
  return localStorage.getItem(ACCESS_KEY)
}

export function getRefreshToken() {
  return localStorage.getItem(REFRESH_KEY)
}

export function setTokens(access, refresh) {
  if (access) localStorage.setItem(ACCESS_KEY, access)
  if (refresh) localStorage.setItem(REFRESH_KEY, refresh)
}

export function clearTokens() {
  localStorage.removeItem(ACCESS_KEY)
  localStorage.removeItem(REFRESH_KEY)
  localStorage.removeItem('user')
}

export function getAuthToken() {
  return getAccessToken()
}

export function setAuthToken(token) {
  localStorage.setItem(ACCESS_KEY, token)
}

export function clearAuthToken() {
  clearTokens()
}

function authHeaders() {
  const token = getAccessToken()
  return token ? { Authorization: `Bearer ${token}` } : {}
}

export function connectWebSocket(token, onMessage) {
  const ws = new WebSocket(`${WS_URL}/ws/notifications?token=${token}`)

  ws.onopen = () => {
    console.log('WebSocket connected')
  }

  ws.onmessage = (event) => {
    try {
      const data = JSON.parse(event.data)
      if (onMessage) onMessage(data)
    } catch (e) {
      console.error('Failed to parse WebSocket message', e)
    }
  }

  ws.onclose = () => {
    console.log('WebSocket disconnected')
  }

  ws.onerror = (error) => {
    console.error('WebSocket error', error)
  }

  return ws
}

let refreshPromise = null

async function tryRefresh() {
  const rt = getRefreshToken()
  if (!rt) return null
  if (refreshPromise) return refreshPromise
  refreshPromise = (async () => {
    try {
      const res = await fetch(API_BASE + '/auth/refresh', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: rt }),
      })
      if (!res.ok) throw new Error('refresh failed')
      const data = await res.json()
      setTokens(data.access_token, data.refresh_token)
      return data.access_token
    } catch (e) {
      clearTokens()
      return null
    } finally {
      refreshPromise = null
    }
  })()
  return refreshPromise
}

export async function apiRequest(path, options = {}) {
  const buildInit = () => ({
    ...options,
    headers: { ...authHeaders(), ...options.headers },
  })

  let res = await fetch(API_BASE + path, buildInit())

  if (res.status === 401 && !path.startsWith('/auth/')) {
    const newAccess = await tryRefresh()
    if (newAccess) {
      const retryInit = {
        ...options,
        headers: { ...authHeaders(), ...options.headers },
      }
      res = await fetch(API_BASE + path, retryInit)
    } else {
      window.location.pathname = '/login'
      throw new Error('Session expired')
    }
  }

  return res
}
