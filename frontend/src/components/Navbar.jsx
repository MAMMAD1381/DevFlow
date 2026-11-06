import { useNavigate, useLocation, Link } from 'react-router-dom'
import { useAuth } from '../AuthContext'
import { getRefreshToken } from '../api'
import { apiRequest } from '../api'
import NotificationBell from './NotificationBell'

export default function Navbar() {
  const { token, user, logout } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()

  const isAuthPage = location.pathname === '/signup' || location.pathname === '/login'

  const handleLogout = async (e) => {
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
    } catch (e) {
      // ignore
    } finally {
      logout()
      navigate('/login')
    }
  }

  return (
    <nav style={{
      background: '#1f2937',
      color: '#fff',
      padding: '1rem 2rem',
      position: 'sticky',
      top: 0,
      zIndex: 100,
    }}>
      <h1 style={{ fontSize: '1.25rem', fontWeight: '600', marginBottom: '0.5rem' }}>
        DevFlow
      </h1>
      <div style={{ display: 'flex', gap: '1rem', flexWrap: 'wrap' }}>
        <Link to="/" style={{ color: '#93c5fd', textDecoration: 'none' }}>Home</Link>
        {!token && <Link to="/signup" style={{ color: '#93c5fd', textDecoration: 'none' }}>Signup</Link>}
        {!token && <Link to="/login" style={{ color: '#93c5fd', textDecoration: 'none' }}>Login</Link>}
        {token && <Link to="/words" style={{ color: '#93c5fd', textDecoration: 'none' }}>Words</Link>}
        {token && <Link to="/review" style={{ color: '#93c5fd', textDecoration: 'none' }}>Review</Link>}
        {token && <Link to="/profile" style={{ color: '#93c5fd', textDecoration: 'none' }}>Profile</Link>}
        {token && user && user.role === 'admin' && <Link to="/admin" style={{ color: '#93c5fd', textDecoration: 'none' }}>Admin</Link>}
        {token && (
          <a
            href="#"
            onClick={handleLogout}
            style={{ color: '#fca5a5', textDecoration: 'none', border: '1px solid #fca5a5', padding: '0.4rem 0.8rem', borderRadius: '4px' }}
          >
            Logout
          </a>
        )}
        {token && <NotificationBell />}
      </div>
      {!isAuthPage && token && (
        <p style={{ marginTop: '0.5rem', fontSize: '0.9rem', color: '#9ca3af' }}>
          Logged in{user ? ` as ${user.username}` : ''}
        </p>
      )}
    </nav>
  )
}
