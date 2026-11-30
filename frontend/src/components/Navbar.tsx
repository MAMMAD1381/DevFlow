import type { MouseEvent } from 'react'
import { Link, NavLink, useNavigate } from 'react-router-dom'
import { useAuth } from '../context/useAuth'
import { apiRequest, getRefreshToken } from '../lib/api'
import NotificationBell from './NotificationBell'

const navLinkClass = ({ isActive }: { isActive: boolean }): string =>
  `whitespace-nowrap shrink-0 border-b-2 py-1 text-sm font-medium transition-colors ${
    isActive
      ? 'border-blue-700 text-slate-950'
      : 'border-transparent text-slate-600 hover:border-slate-300 hover:text-slate-950'
  }`

export default function Navbar() {
  const { token, user, logout } = useAuth()
  const navigate = useNavigate()

  const handleLogout = async (e: MouseEvent<HTMLButtonElement>): Promise<void> => {
    e.preventDefault()
    try {
      const rt = getRefreshToken()
      if (rt) {
        await apiRequest('/auth/logout', {
          method: 'POST',
          json: { refresh_token: rt },
          skipAuthRefresh: true,
        })
      }
    } catch {
      // Clear local session even if logout request fails
    } finally {
      logout()
      navigate('/login')
    }
  }

  return (
    <header className="sticky top-0 z-40 border-b border-slate-200 bg-white/95 backdrop-blur">
      <div className="mx-auto flex max-w-5xl items-center justify-between gap-8 px-4 py-3.5 sm:px-6">
        <Link
          to="/"
          className="shrink-0 text-lg font-bold tracking-tight whitespace-nowrap text-slate-950"
        >
          DevFlow
        </Link>

        <nav aria-label="Main navigation" className="flex items-center gap-5 overflow-x-auto">
          <NavLink to="/" end className={navLinkClass}>
            Home
          </NavLink>
          {token ? (
            <>
              <NavLink to="/words" className={navLinkClass}>
                Words
              </NavLink>
              <NavLink to="/review" className={navLinkClass}>
                Review
              </NavLink>
              <NavLink to="/profile" className={navLinkClass}>
                Profile
              </NavLink>
              {user?.role === 'admin' && (
                <NavLink to="/admin" className={navLinkClass}>
                  Admin
                </NavLink>
              )}
            </>
          ) : (
            <NavLink to="/login" className={navLinkClass}>
              Log in
            </NavLink>
          )}
        </nav>

        <div className="flex shrink-0 items-center gap-3">
          {token ? (
            <>
              <NotificationBell />
              <button
                type="button"
                onClick={handleLogout}
                className="shrink-0 rounded-lg border border-slate-300 bg-white px-3.5 py-1.5 text-sm font-medium whitespace-nowrap text-slate-700 transition-colors hover:bg-slate-100 hover:text-slate-950 focus-visible:ring-2 focus-visible:ring-blue-600 focus-visible:outline-none"
              >
                Log out
              </button>
            </>
          ) : (
            <Link
              to="/signup"
              className="shrink-0 rounded-lg bg-blue-700 px-4 py-1.5 text-sm font-medium whitespace-nowrap text-white transition-colors hover:bg-blue-800 focus-visible:ring-2 focus-visible:ring-blue-600 focus-visible:outline-none"
            >
              Sign up
            </Link>
          )}
        </div>
      </div>
    </header>
  )
}
