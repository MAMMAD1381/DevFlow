import { useState, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { apiRequest } from '../api'
import { useAuth } from '../AuthContext'

const PAGE_SIZE = 20

export default function Admin() {
  const { token, user } = useAuth()
  const [users, setUsers] = useState([])
  const [offset, setOffset] = useState(0)
  const [total, setTotal] = useState(0)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const navigate = useNavigate()

  useEffect(() => {
    if (!token) {
      navigate('/login')
      return
    }
    if (!user || user.role !== 'admin') {
      navigate('/')
      return
    }
    loadUsers(0)
  }, [token, user, navigate])

  const loadUsers = async (newOffset = 0) => {
    setLoading(true)
    setError('')
    try {
      const params = new URLSearchParams()
      params.set('offset', String(newOffset))
      params.set('limit', String(PAGE_SIZE))
      const res = await apiRequest(`/admin/users?${params.toString()}`)
      if (!res.ok) throw new Error('Failed to load users')
      const data = await res.json()
      setUsers(data)
      setOffset(newOffset)
      // API returns list without total; approximate
      setTotal(data.length < PAGE_SIZE ? newOffset + data.length : newOffset + data.length + 1)
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div>
      <h2>Admin — Users</h2>
      {error && <div style={{ color: '#dc2626', background: '#fee2e2', padding: '0.75rem', borderRadius: '6px', marginBottom: '1rem' }}>{error}</div>}
      {loading ? (
        <p style={{ textAlign: 'center', color: '#6b7280', padding: '2rem' }}>Loading...</p>
      ) : (
        <>
          <table style={{ width: '100%', borderCollapse: 'collapse', marginBottom: '1rem' }}>
            <thead>
              <tr>
                <th style={{ textAlign: 'left', padding: '0.75rem', borderBottom: '1px solid #e5e7eb' }}>ID</th>
                <th style={{ textAlign: 'left', padding: '0.75rem', borderBottom: '1px solid #e5e7eb' }}>Username</th>
                <th style={{ textAlign: 'left', padding: '0.75rem', borderBottom: '1px solid #e5e7eb' }}>Email</th>
                <th style={{ textAlign: 'left', padding: '0.75rem', borderBottom: '1px solid #e5e7eb' }}>Role</th>
                <th style={{ textAlign: 'left', padding: '0.75rem', borderBottom: '1px solid #e5e7eb' }}>Phone</th>
              </tr>
            </thead>
            <tbody>
              {users.map((u) => (
                <tr key={u.id}>
                  <td style={{ padding: '0.75rem', borderBottom: '1px solid #e5e7eb' }}>{u.id}</td>
                  <td style={{ padding: '0.75rem', borderBottom: '1px solid #e5e7eb' }}>{u.username}</td>
                  <td style={{ padding: '0.75rem', borderBottom: '1px solid #e5e7eb' }}>{u.email}</td>
                  <td style={{ padding: '0.75rem', borderBottom: '1px solid #e5e7eb' }}>{u.role}</td>
                  <td style={{ padding: '0.75rem', borderBottom: '1px solid #e5e7eb' }}>{u.phone}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <div style={{ display: 'flex', gap: '0.5rem' }}>
            <button disabled={offset <= 0} onClick={() => loadUsers(Math.max(0, offset - PAGE_SIZE))}>Prev</button>
            <button disabled={users.length < PAGE_SIZE} onClick={() => loadUsers(offset + PAGE_SIZE)}>Next</button>
          </div>
        </>
      )}
    </div>
  )
}
