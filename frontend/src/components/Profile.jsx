import { useState, useEffect } from 'react'
import { apiRequest } from '../api'
import { useAuth } from '../AuthContext'

export default function Profile() {
  const { token, logout } = useAuth()
  const [user, setUser] = useState(null)
  const [profileForm, setProfileForm] = useState({ username: '', phone: '', password: '' })
  const [error, setError] = useState('')

  useEffect(() => {
    if (!token) {
      window.location.pathname = '/login'
      return
    }
    loadProfile()
  }, [token])

  const loadProfile = async () => {
    try {
      const res = await apiRequest('/users/me')
      const data = await res.json()
      setUser(data)
      setProfileForm({ username: data.username || '', phone: data.phone || '', password: '' })
    } catch (e) {
      setError(e.message)
    }
  }

  const handleChange = (e) => {
    setProfileForm({ ...profileForm, [e.target.name]: e.target.value })
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')
    try {
      const body = {}
      if (profileForm.username) body.username = profileForm.username
      if (profileForm.phone) body.phone = profileForm.phone
      else body.phone = null
      if (profileForm.password) body.password = profileForm.password
      const res = await apiRequest('/users/me', {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      })
      if (res.ok) {
        await loadProfile()
      } else {
        const err = await res.json()
        setError(normalizeError(err.detail) || 'Failed to update profile')
      }
    } catch (e) {
      setError(e.message)
    }
  }

  const handleDeleteAccount = async () => {
    if (!confirm('Delete your account? This cannot be undone.')) return
    try {
      const res = await apiRequest('/users/me', { method: 'DELETE' })
      if (res.ok) {
        logout()
        window.location.pathname = '/'
      } else {
        setError('Failed to delete account')
      }
    } catch (e) {
      setError(e.message)
    }
  }

  return (
    <div>
      <h2>Profile</h2>
      {user && (
        <div style={{ background: '#fff', border: '1px solid #e5e7eb', borderRadius: '8px', padding: '1rem', marginBottom: '1rem' }}>
          <p><strong>Username:</strong> {user.username}</p>
          <p><strong>Email:</strong> {user.email}</p>
          <p><strong>Phone:</strong> {user.phone}</p>
        </div>
      )}
      {error && <div style={{ color: '#dc2626', background: '#fee2e2', padding: '0.75rem', borderRadius: '6px', marginBottom: '1rem' }}>{error}</div>}
      <h3>Edit Profile</h3>
      <form onSubmit={handleSubmit} style={{ background: '#f9fafb', padding: '1.5rem', borderRadius: '8px', border: '1px solid #e5e7eb' }}>
        <label style={{ display: 'block', marginBottom: '0.4rem', fontWeight: '500' }}>Username</label>
        <input name="username" value={profileForm.username} onChange={handleChange} required style={{ width: '100%', padding: '0.6rem', marginBottom: '1rem', border: '1px solid #d1d5db', borderRadius: '6px' }} />
        <label style={{ display: 'block', marginBottom: '0.4rem', fontWeight: '500' }}>Phone</label>
        <input name="phone" value={profileForm.phone} onChange={handleChange} style={{ width: '100%', padding: '0.6rem', marginBottom: '1rem', border: '1px solid #d1d5db', borderRadius: '6px' }} />
        <label style={{ display: 'block', marginBottom: '0.4rem', fontWeight: '500' }}>New Password (optional)</label>
        <input name="password" value={profileForm.password} onChange={handleChange} type="password" style={{ width: '100%', padding: '0.6rem', marginBottom: '1rem', border: '1px solid #d1d5db', borderRadius: '6px' }} placeholder="leave blank to keep current" />
        <button type="submit" style={{ padding: '0.6rem 1.2rem', background: '#3b82f6', color: '#fff', border: 'none', borderRadius: '6px', cursor: 'pointer' }}>Save Changes</button>
      </form>
      <button onClick={handleDeleteAccount} style={{ marginTop: '1rem', padding: '0.6rem 1.2rem', background: '#ef4444', color: '#fff', border: 'none', borderRadius: '6px', cursor: 'pointer' }}>Delete Account</button>
    </div>
  )
}

function normalizeError(detail) {
  if (Array.isArray(detail)) return detail.map((d) => d.msg || JSON.stringify(d)).join(', ')
  if (typeof detail === 'object' && detail !== null) return JSON.stringify(detail)
  return detail
}
