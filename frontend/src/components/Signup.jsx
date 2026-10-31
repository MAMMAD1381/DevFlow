import { useState } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { apiRequest, setAuthToken } from '../api'
import { useAuth } from '../AuthContext'

export default function Signup() {
  const [form, setForm] = useState({ username: '', email: '', password: '', phone: '' })
  const [error, setError] = useState('')
  const navigate = useNavigate()
  const { login } = useAuth()

  const handleChange = (e) => {
    setForm({ ...form, [e.target.name]: e.target.value })
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')
    try {
      const res = await apiRequest('/auth/signup', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(form),
      })
      if (res.ok) {
        const data = await res.json()
        login(data.access_token)
        navigate('/words')
      } else {
        const err = await res.json()
        setError(err.detail || 'Signup failed')
      }
    } catch (e) {
      setError(e.message)
    }
  }

  return (
    <div>
      <h2>Create Account</h2>
      {error && <div style={{ color: '#dc2626', background: '#fee2e2', padding: '0.75rem', borderRadius: '6px', marginBottom: '1rem' }}>{error}</div>}
      <form onSubmit={handleSubmit} style={{ background: '#f9fafb', padding: '1.5rem', borderRadius: '8px', border: '1px solid #e5e7eb' }}>
        <label style={{ display: 'block', marginBottom: '0.4rem', fontWeight: '500' }}>Username</label>
        <input name="username" value={form.username} onChange={handleChange} required style={{ width: '100%', padding: '0.6rem', marginBottom: '1rem', border: '1px solid #d1d5db', borderRadius: '6px' }} placeholder="e.g. ali" />
        <label style={{ display: 'block', marginBottom: '0.4rem', fontWeight: '500' }}>Email</label>
        <input name="email" value={form.email} onChange={handleChange} required type="email" style={{ width: '100%', padding: '0.6rem', marginBottom: '1rem', border: '1px solid #d1d5db', borderRadius: '6px' }} placeholder="e.g. ali@example.com" />
        <label style={{ display: 'block', marginBottom: '0.4rem', fontWeight: '500' }}>Password</label>
        <input name="password" value={form.password} onChange={handleChange} required type="password" style={{ width: '100%', padding: '0.6rem', marginBottom: '1rem', border: '1px solid #d1d5db', borderRadius: '6px' }} />
        <label style={{ display: 'block', marginBottom: '0.4rem', fontWeight: '500' }}>Phone</label>
        <input name="phone" value={form.phone} onChange={handleChange} required style={{ width: '100%', padding: '0.6rem', marginBottom: '1rem', border: '1px solid #d1d5db', borderRadius: '6px' }} placeholder="e.g. 09123456789" />
        <button type="submit" style={{ padding: '0.6rem 1.2rem', background: '#3b82f6', color: '#fff', border: 'none', borderRadius: '6px', cursor: 'pointer' }}>Sign up</button>
      </form>
      <p style={{ marginTop: '1rem' }}>
        Already have an account? <Link to="/login" style={{ color: '#3b82f6' }}>Log in</Link>
      </p>
    </div>
  )
}
