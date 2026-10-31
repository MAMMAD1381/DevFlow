import { useNavigate, useLocation } from 'react-router-dom'
import { useAuth } from '../AuthContext'

export default function Navbar() {
  const { token, logout } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()

  const isAuthPage = location.pathname === '/signup' || location.pathname === '/login'

  const handleLogout = (e) => {
    e.preventDefault()
    fetch('/auth/logout', {
      method: 'POST',
      headers: { Authorization: `Bearer ${token}` },
    }).finally(() => {
      logout()
      navigate('/login')
    })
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
        <a href="/" style={{ color: '#93c5fd', textDecoration: 'none' }}>Home</a>
        {!token && <a href="/signup" style={{ color: '#93c5fd', textDecoration: 'none' }}>Signup</a>}
        {!token && <a href="/login" style={{ color: '#93c5fd', textDecoration: 'none' }}>Login</a>}
        {token && <a href="/words" style={{ color: '#93c5fd', textDecoration: 'none' }}>Words</a>}
        {token && <a href="/review" style={{ color: '#93c5fd', textDecoration: 'none' }}>Review</a>}
        {token && <a href="/profile" style={{ color: '#93c5fd', textDecoration: 'none' }}>Profile</a>}
        {token && (
          <a
            href="#"
            onClick={handleLogout}
            style={{ color: '#fca5a5', textDecoration: 'none', border: '1px solid #fca5a5', padding: '0.4rem 0.8rem', borderRadius: '4px' }}
          >
            Logout
          </a>
        )}
      </div>
      {!isAuthPage && token && (
        <p style={{ marginTop: '0.5rem', fontSize: '0.9rem', color: '#9ca3af' }}>
          Logged in
        </p>
      )}
    </nav>
  )
}
