import { createContext, useContext, useState, useEffect } from 'react'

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
    localStorage.removeItem(ACCESS_KEY)
    localStorage.removeItem(REFRESH_KEY)
    localStorage.removeItem(USER_KEY)
    setToken(null)
    setRefreshToken(null)
    setUser(null)
  }

  return (
    <AuthContext.Provider value={{ token, refreshToken, user, login, logout, updateUser }}>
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
