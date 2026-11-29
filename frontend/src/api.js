const API_BASE = (import.meta.env.VITE_API_BASE || '').replace(/\/+$/, '')
const API_PREFIX = '/api/v1'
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
  let reconnectAttempts = 0
  const maxReconnectAttempts = 5
  let reconnectTimeout = null
  let shouldReconnect = true
  let ws = null

  function createConnection() {
    ws = new WebSocket(`${WS_URL}/ws/notifications?token=${token}`)

    ws.onopen = () => {
      console.log('WebSocket connected')
      reconnectAttempts = 0
    }

    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data)
        if (data?.type === 'ping') {
          if (ws.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify({ type: 'pong' }))
          }
          return
        }
        if (onMessage) onMessage(data)
      } catch (e) {
        console.error('Failed to parse WebSocket message', e)
      }
    }

    ws.onclose = () => {
      console.log('WebSocket disconnected')
      if (shouldReconnect && reconnectAttempts < maxReconnectAttempts) {
        reconnectAttempts++
        const delay = Math.min(1000 * Math.pow(2, reconnectAttempts), 30000)
        console.log(`Reconnecting in ${delay}ms (attempt ${reconnectAttempts}/${maxReconnectAttempts})`)
        reconnectTimeout = setTimeout(createConnection, delay)
      }
    }

    ws.onerror = (error) => {
      console.error('WebSocket error', error)
    }
  }

  createConnection()

  return {
    ws,
    disconnect: () => {
      shouldReconnect = false
      if (reconnectTimeout) {
        clearTimeout(reconnectTimeout)
        reconnectTimeout = null
      }
      if (ws) {
        ws.close()
      }
    },
    reconnect: () => {
      shouldReconnect = true
      reconnectAttempts = 0
      if (reconnectTimeout) {
        clearTimeout(reconnectTimeout)
        reconnectTimeout = null
      }
      if (ws) {
        ws.close()
      }
      createConnection()
    },
  }
}

let refreshPromise = null

async function tryRefresh() {
  const rt = getRefreshToken()
  if (!rt) return null
  if (refreshPromise) return refreshPromise
  refreshPromise = (async () => {
    try {
      const res = await fetch(API_BASE + API_PREFIX + '/auth/refresh', {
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

  let res = await fetch(API_BASE + API_PREFIX + path, buildInit())

  if (res.status === 401 && !path.startsWith('/auth/')) {
    const newAccess = await tryRefresh()
    if (newAccess) {
      const retryInit = {
        ...options,
        headers: { ...authHeaders(), ...options.headers },
      }
      res = await fetch(API_BASE + API_PREFIX + path, retryInit)
    } else {
      window.location.pathname = '/login'
      throw new Error('Session expired')
    }
  }

  return res
}
