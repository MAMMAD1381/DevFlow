import { useEffect, useRef, useState, type ReactNode } from 'react'
import { connectWebSocket, type WebSocketConnection } from '../lib/ws'
import type { NotificationItem, UserResponse } from '../types/api'
import { AuthContext } from './useAuth'

const ACCESS_KEY = 'access_token'
const REFRESH_KEY = 'refresh_token'
const USER_KEY = 'user'

function parseStoredUser(raw: string | null): UserResponse | null {
  if (!raw) return null
  try {
    return JSON.parse(raw) as UserResponse
  } catch {
    return null
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(() => localStorage.getItem(ACCESS_KEY))
  const [refreshToken, setRefreshToken] = useState<string | null>(() =>
    localStorage.getItem(REFRESH_KEY),
  )
  const [user, setUser] = useState<UserResponse | null>(() =>
    parseStoredUser(localStorage.getItem(USER_KEY)),
  )
  const [notifications, setNotifications] = useState<NotificationItem[]>([])
  const wsRef = useRef<WebSocketConnection | null>(null)
  const timeoutRefs = useRef<Record<number, ReturnType<typeof setTimeout>>>({})

  useEffect(() => {
    const handleStorage = (): void => {
      setToken(localStorage.getItem(ACCESS_KEY))
      setRefreshToken(localStorage.getItem(REFRESH_KEY))
      setUser(parseStoredUser(localStorage.getItem(USER_KEY)))
    }
    window.addEventListener('storage', handleStorage)
    return () => window.removeEventListener('storage', handleStorage)
  }, [])

  useEffect(() => {
    if (!token) return

    const timeouts = timeoutRefs.current
    wsRef.current = connectWebSocket(token, (notification) => {
      const id = Date.now() + Math.random()
      let message: string
      if (typeof notification === 'string') {
        message = notification
      } else if (
        typeof notification === 'object' &&
        notification !== null &&
        'message' in notification &&
        typeof (notification as { message?: unknown }).message === 'string'
      ) {
        message = (notification as { message: string }).message
      } else {
        message = JSON.stringify(notification)
      }

      setNotifications((prev) => [{ id, message }, ...prev])

      const timeout = setTimeout(() => {
        setNotifications((prev) => prev.filter((n) => n.id !== id))
        delete timeouts[id]
      }, 5000)
      timeouts[id] = timeout
    })

    return () => {
      Object.values(timeouts).forEach((t) => clearTimeout(t))
      for (const key of Object.keys(timeouts)) {
        delete timeouts[Number(key)]
      }
      if (wsRef.current) {
        wsRef.current.disconnect()
        wsRef.current = null
      }
    }
  }, [token])

  const login = (
    newToken: string,
    newRefreshToken: string | null = null,
    newUser: UserResponse | null = null,
  ): void => {
    localStorage.setItem(ACCESS_KEY, newToken)
    if (newRefreshToken) localStorage.setItem(REFRESH_KEY, newRefreshToken)
    if (newUser) localStorage.setItem(USER_KEY, JSON.stringify(newUser))
    setToken(newToken)
    setRefreshToken(newRefreshToken)
    if (newUser) setUser(newUser)
  }

  const updateUser = (newUser: UserResponse | null): void => {
    if (newUser) localStorage.setItem(USER_KEY, JSON.stringify(newUser))
    setUser(newUser)
  }

  const logout = (): void => {
    if (wsRef.current) {
      wsRef.current.disconnect()
      wsRef.current = null
    }
    setNotifications([])
    localStorage.removeItem(ACCESS_KEY)
    localStorage.removeItem(REFRESH_KEY)
    localStorage.removeItem(USER_KEY)
    setToken(null)
    setRefreshToken(null)
    setUser(null)
  }

  return (
    <AuthContext.Provider
      value={{ token, refreshToken, user, notifications, login, logout, updateUser }}
    >
      {children}
    </AuthContext.Provider>
  )
}
