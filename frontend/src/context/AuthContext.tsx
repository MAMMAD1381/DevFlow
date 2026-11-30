import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import {
  clearStoredSession,
  getAccessToken,
  getRefreshToken,
  getStoredUser,
  registerAuthHandlers,
  setStoredSession,
  setStoredUser,
  tryRefresh,
} from '../lib/api'
import { connectWebSocket, type WebSocketConnection } from '../lib/ws'
import type { NotificationItem, TokenResponse, UserResponse } from '../types/api'
import { AuthContext } from './useAuth'

function parseWsNotification(payload: unknown): { type?: string; message: string } {
  if (typeof payload === 'string') {
    return { message: payload }
  }
  if (typeof payload === 'object' && payload !== null) {
    const record = payload as { type?: unknown; message?: unknown }
    const type = typeof record.type === 'string' ? record.type : undefined
    if (typeof record.message === 'string' && record.message.trim() !== '') {
      return { type, message: record.message }
    }
    return { type, message: JSON.stringify(payload) }
  }
  return { message: String(payload) }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(() => getAccessToken())
  const [refreshToken, setRefreshToken] = useState<string | null>(() => getRefreshToken())
  const [user, setUser] = useState<UserResponse | null>(() => getStoredUser())
  const [sessionMessage, setSessionMessage] = useState<string | null>(null)
  const [notifications, setNotifications] = useState<NotificationItem[]>([])
  const wsRef = useRef<WebSocketConnection | null>(null)

  const clearClientSession = useCallback((message?: string | null): void => {
    if (wsRef.current) {
      wsRef.current.disconnect()
      wsRef.current = null
    }
    clearStoredSession()
    setNotifications([])
    setToken(null)
    setRefreshToken(null)
    setUser(null)
    if (message !== undefined) {
      setSessionMessage(message)
    }
  }, [])

  useEffect(() => {
    const unregister = registerAuthHandlers({
      onSessionRefreshed: (tokens: TokenResponse) => {
        setToken(tokens.access_token)
        setRefreshToken(tokens.refresh_token)
        setUser(tokens.user)
        setSessionMessage(null)
      },
      onSessionCleared: (reason?: string | null) => {
        clearClientSession(reason ?? null)
      },
    })

    const handleStorage = (): void => {
      setToken(getAccessToken())
      setRefreshToken(getRefreshToken())
      setUser(getStoredUser())
    }
    window.addEventListener('storage', handleStorage)

    return () => {
      unregister()
      window.removeEventListener('storage', handleStorage)
    }
  }, [clearClientSession])

  const isAuthenticated = Boolean(token)

  useEffect(() => {
    if (!isAuthenticated) return

    const connection = connectWebSocket({
      getToken: getAccessToken,
      onRefreshToken: tryRefresh,
      onAuthFailure: () => {
        clearClientSession('Your session has expired. Please log in again.')
      },
      onMessage: (payload) => {
        const parsed = parseWsNotification(payload)
        const id = `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
        const receivedAt = new Date().toLocaleTimeString([], {
          hour: '2-digit',
          minute: '2-digit',
        })
        setNotifications((prev) => [{ id, ...parsed, receivedAt }, ...prev])
      },
    })
    wsRef.current = connection

    return () => {
      connection.disconnect()
      if (wsRef.current === connection) {
        wsRef.current = null
      }
    }
  }, [isAuthenticated, clearClientSession])

  const login = useCallback(
    (
      newToken: string,
      newRefreshToken: string | null = null,
      newUser: UserResponse | null = null,
    ): void => {
      setStoredSession(newToken, newRefreshToken, newUser ?? undefined)
      setSessionMessage(null)
      setToken(newToken)
      setRefreshToken(newRefreshToken)
      if (newUser) setUser(newUser)
    },
    [],
  )

  const updateUser = useCallback((newUser: UserResponse | null): void => {
    setStoredUser(newUser)
    setUser(newUser)
  }, [])

  const logout = useCallback(
    (message: string | null = null): void => {
      clearClientSession(message)
    },
    [clearClientSession],
  )

  const clearSessionMessage = useCallback((): void => {
    setSessionMessage(null)
  }, [])

  const dismissNotification = useCallback((id: string): void => {
    setNotifications((prev) => prev.filter((item) => item.id !== id))
  }, [])

  const clearNotifications = useCallback((): void => {
    setNotifications([])
  }, [])

  const value = useMemo(
    () => ({
      token,
      refreshToken,
      user,
      sessionMessage,
      notifications,
      login,
      logout,
      updateUser,
      clearSessionMessage,
      dismissNotification,
      clearNotifications,
    }),
    [
      token,
      refreshToken,
      user,
      sessionMessage,
      notifications,
      login,
      logout,
      updateUser,
      clearSessionMessage,
      dismissNotification,
      clearNotifications,
    ],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
