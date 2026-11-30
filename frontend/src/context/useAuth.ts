import { createContext, useContext } from 'react'
import type { NotificationItem, UserResponse } from '../types/api'

export interface AuthContextValue {
  token: string | null
  refreshToken: string | null
  user: UserResponse | null
  sessionMessage: string | null
  notifications: NotificationItem[]
  login: (newToken: string, newRefreshToken?: string | null, newUser?: UserResponse | null) => void
  logout: (message?: string | null) => void
  updateUser: (newUser: UserResponse | null) => void
  clearSessionMessage: () => void
  dismissNotification: (id: string) => void
  clearNotifications: () => void
}

export const AuthContext = createContext<AuthContextValue | null>(null)

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext)
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider')
  }
  return context
}
