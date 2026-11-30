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

export function connectWebSocket(
  token: string,
  onMessage?: (payload: unknown) => void,
): WebSocketConnection {
  let reconnectAttempts = 0
  const maxReconnectAttempts = 5
  let reconnectTimeout: ReturnType<typeof setTimeout> | null = null
  let shouldReconnect = true
  let ws: WebSocket | null = null

  const createConnection = (): void => {
    const baseUrl = resolveWsUrl()
    ws = new WebSocket(`${baseUrl}/ws/notifications?token=${encodeURIComponent(token)}`)

    ws.onopen = () => {
      reconnectAttempts = 0
    }

    ws.onmessage = (event: MessageEvent<string>) => {
      try {
        const data: unknown = JSON.parse(event.data)
        if (
          typeof data === 'object' &&
          data !== null &&
          'type' in data &&
          (data as { type?: unknown }).type === 'ping'
        ) {
          if (ws?.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify({ type: 'pong' }))
          }
          return
        }
        onMessage?.(data)
      } catch {
        // Ignore non-JSON frames
      }
    }

    ws.onclose = () => {
      if (shouldReconnect && reconnectAttempts < maxReconnectAttempts) {
        reconnectAttempts += 1
        const delay = Math.min(1000 * 2 ** reconnectAttempts, 30000)
        reconnectTimeout = setTimeout(createConnection, delay)
      }
    }

    ws.onerror = () => {
      // Handled via onclose reconnect
    }
  }

  createConnection()

  return {
    disconnect: () => {
      shouldReconnect = false
      if (reconnectTimeout !== null) {
        clearTimeout(reconnectTimeout)
        reconnectTimeout = null
      }
      ws?.close()
    },
    reconnect: () => {
      shouldReconnect = true
      reconnectAttempts = 0
      if (reconnectTimeout !== null) {
        clearTimeout(reconnectTimeout)
        reconnectTimeout = null
      }
      ws?.close()
      createConnection()
    },
  }
}
