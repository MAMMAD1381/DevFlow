import { createContext, useContext, useState, useEffect, useRef } from 'react'
import { connectWebSocket } from './api'

const AuthContext = createContext(null)

const ACCESS_KEY = 'access_token'
const REFRESH_KEY = 'refresh_token'
const USER_KEY = 'user'

export function AuthProvider({ children }) {
  const [token, setToken] = useState(() => localStorage.getItem(ACCESS_KEY))
  const [refreshToken, setRefreshToken] = useState(() => localStorage.getItem(REFRESH_KEY))
  const [user, setUser] = useState(() => {
    const raw = localStorage.getItem(USER_KEY)
    try { return raw ? JSON.parse(raw) : null } catch { return null }
  })
  const [notifications, setNotifications] = useState([])
  const wsRef = useRef(null)
  const timeoutRefs = useRef({})

  useEffect(() => {
    const handleStorage = () => {
      setToken(localStorage.getItem(ACCESS_KEY))
      setRefreshToken(localStorage.getItem(REFRESH_KEY))
      const raw = localStorage.getItem(USER_KEY)
      try { setUser(raw ? JSON.parse(raw) : null) } catch { setUser(null) }
    }
    window.addEventListener('storage', handleStorage)
    return () => window.removeEventListener('storage', handleStorage)
  }, [])

  useEffect(() => {
    if (!token) return

    wsRef.current = connectWebSocket(token, (notification) => {
      const id = Date.now() + Math.random()
      const message = typeof notification === 'string' ? notification : notification.message || JSON.stringify(notification)
      setNotifications((prev) => [{ id, message }, ...prev])

      // Auto-dismiss after 5 seconds
      const timeout = setTimeout(() => {
        setNotifications((prev) => prev.filter((n) => n.id !== id))
        delete timeoutRefs.current[id]
      }, 5000)
      timeoutRefs.current[id] = timeout
    })

    return () => {
      // Clear all pending timeouts
      Object.values(timeoutRefs.current).forEach((t) => clearTimeout(t))
      timeoutRefs.current = {}

      if (wsRef.current) {
        wsRef.current.disconnect()
        wsRef.current = null
      }
    }
  }, [token])

  const login = (newToken, newRefreshToken, newUser = null) => {
    localStorage.setItem(ACCESS_KEY, newToken)
    if (newRefreshToken) localStorage.setItem(REFRESH_KEY, newRefreshToken)
    if (newUser) localStorage.setItem(USER_KEY, JSON.stringify(newUser))
    setToken(newToken)
    setRefreshToken(newRefreshToken)
    if (newUser) setUser(newUser)
  }

  const updateUser = (newUser) => {
    if (newUser) localStorage.setItem(USER_KEY, JSON.stringify(newUser))
    setUser(newUser)
  }

  const logout = () => {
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
    <AuthContext.Provider value={{ token, refreshToken, user, notifications, login, logout, updateUser }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const context = useContext(AuthContext)
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider')
  }
  return context
}
