import { runtimeEnv } from '../config/env'

export function resolveWsUrl(): string {
  if (runtimeEnv.wsUrl) {
    return runtimeEnv.wsUrl
  }
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  return `${protocol}//${window.location.host}`
}

export interface WebSocketConnection {
  disconnect: () => void
  reconnect: () => void
}

export interface ConnectWebSocketOptions {
  getToken: () => string | null
  onRefreshToken?: () => Promise<string | null>
  onAuthFailure?: () => void
  onMessage?: (payload: unknown) => void
}

export function connectWebSocket({
  getToken,
  onRefreshToken,
  onAuthFailure,
  onMessage,
}: ConnectWebSocketOptions): WebSocketConnection {
  let reconnectAttempts = 0
  const maxReconnectAttempts = 5
  let reconnectTimeout: ReturnType<typeof setTimeout> | null = null
  let shouldReconnect = true
  let refreshAttemptedForAuthError = false
  let ws: WebSocket | null = null

  const clearTimer = (): void => {
    if (reconnectTimeout !== null) {
      clearTimeout(reconnectTimeout)
      reconnectTimeout = null
    }
  }

  const detachAndClose = (): void => {
    if (!ws) return
    ws.onopen = null
    ws.onmessage = null
    ws.onclose = null
    ws.onerror = null
    if (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING) {
      ws.close(1000)
    }
    ws = null
  }

  const createConnection = (): void => {
    if (!shouldReconnect) return
    const token = getToken()
    if (!token) return

    detachAndClose()
    const baseUrl = resolveWsUrl()
    const socket = new WebSocket(`${baseUrl}/ws/notifications`)
    ws = socket

    socket.onopen = () => {
      const activeToken = getToken()
      if (!activeToken) {
        socket.close(1000)
        return
      }
      socket.send(JSON.stringify({ type: 'auth', token: activeToken }))
    }

    socket.onmessage = (event: MessageEvent<string>) => {
      reconnectAttempts = 0
      refreshAttemptedForAuthError = false
      try {
        const data: unknown = JSON.parse(event.data)
        if (
          typeof data === 'object' &&
          data !== null &&
          'type' in data &&
          (data as { type?: unknown }).type === 'ping'
        ) {
          if (socket.readyState === WebSocket.OPEN) {
            socket.send(JSON.stringify({ type: 'pong' }))
          }
          return
        }
        onMessage?.(data)
      } catch {
        // Ignore non-JSON frames
      }
    }

    socket.onclose = (event: CloseEvent) => {
      if (ws === socket) {
        ws = null
      }
      if (!shouldReconnect || event.code === 1000) {
        return
      }

      if (event.code === 4001) {
        if (refreshAttemptedForAuthError || !onRefreshToken) {
          shouldReconnect = false
          onAuthFailure?.()
          return
        }
        refreshAttemptedForAuthError = true
        void onRefreshToken().then((freshToken) => {
          if (!shouldReconnect) return
          if (freshToken) {
            reconnectAttempts = 0
            createConnection()
          } else {
            shouldReconnect = false
            onAuthFailure?.()
          }
        })
        return
      }

      refreshAttemptedForAuthError = false
      if (reconnectAttempts < maxReconnectAttempts) {
        reconnectAttempts += 1
        const delay = Math.min(1000 * 2 ** reconnectAttempts, 30000)
        clearTimer()
        reconnectTimeout = setTimeout(createConnection, delay)
      }
    }

    socket.onerror = () => {
      // Closed socket triggers onclose handler
    }
  }

  createConnection()

  return {
    disconnect: () => {
      shouldReconnect = false
      clearTimer()
      detachAndClose()
    },
    reconnect: () => {
      shouldReconnect = true
      reconnectAttempts = 0
      refreshAttemptedForAuthError = false
      clearTimer()
      detachAndClose()
      createConnection()
    },
  }
}
