import type { MouseEvent } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../context/useAuth'
import { apiRequest, getRefreshToken } from '../lib/api'
import NotificationBell from './NotificationBell'

export default function Navbar() {
  const { token, user, logout } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()

  const isAuthPage = location.pathname === '/signup' || location.pathname === '/login'

  const handleLogout = async (e: MouseEvent<HTMLButtonElement>): Promise<void> => {
    e.preventDefault()
    try {
      const rt = getRefreshToken()
      if (rt) {
        await apiRequest('/auth/logout', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ refresh_token: rt }),
        })
      }
    } catch {
      // Ignore logout network failures and clear client session
    } finally {
      logout()
      navigate('/login')
    }
  }

  return (
    <nav className="sticky top-0 z-40 bg-slate-800 px-6 py-4 text-white shadow-sm">
      <div className="mx-auto max-w-4xl">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <Link to="/" className="text-xl font-semibold text-white hover:text-blue-200">
            DevFlow
          </Link>
          <div className="flex flex-wrap items-center gap-4 text-sm">
            <Link to="/" className="text-blue-300 hover:text-white">
              Home
            </Link>
            {!token && (
              <Link to="/signup" className="text-blue-300 hover:text-white">
                Signup
              </Link>
            )}
            {!token && (
              <Link to="/login" className="text-blue-300 hover:text-white">
                Login
              </Link>
            )}
            {token && (
              <Link to="/words" className="text-blue-300 hover:text-white">
                Words
              </Link>
            )}
            {token && (
              <Link to="/review" className="text-blue-300 hover:text-white">
                Review
              </Link>
            )}
            {token && (
              <Link to="/profile" className="text-blue-300 hover:text-white">
                Profile
              </Link>
            )}
            {token && user?.role === 'admin' && (
              <Link to="/admin" className="text-blue-300 hover:text-white">
                Admin
              </Link>
            )}
            {token && (
              <button
                type="button"
                onClick={handleLogout}
                className="rounded border border-red-300 px-3 py-1 text-red-200 hover:bg-red-500/20"
              >
                Logout
              </button>
            )}
            {token && <NotificationBell />}
          </div>
        </div>
        {!isAuthPage && token && (
          <p className="mt-2 text-xs text-slate-300">
            Logged in{user ? ` as ${user.username}` : ''}
          </p>
        )}
      </div>
    </nav>
  )
}
