import { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../context/useAuth'
import { apiRequest } from '../lib/api'
import type { UserResponse } from '../types/api'

const PAGE_SIZE = 20

export default function AdminPage() {
  const { token, user } = useAuth()
  const [users, setUsers] = useState<UserResponse[]>([])
  const [offset, setOffset] = useState(0)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const navigate = useNavigate()

  const loadUsers = useCallback(async (newOffset = 0): Promise<void> => {
    setLoading(true)
    setError('')
    try {
      const params = new URLSearchParams()
      params.set('offset', String(newOffset))
      params.set('limit', String(PAGE_SIZE))
      const res = await apiRequest(`/admin/users?${params.toString()}`)
      if (!res.ok) throw new Error('Failed to load users')
      const data = (await res.json()) as UserResponse[]
      setUsers(data)
      setOffset(newOffset)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load users')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    if (!token) {
      navigate('/login')
      return
    }
    if (!user || user.role !== 'admin') {
      navigate('/')
      return
    }
    void loadUsers(0)
  }, [token, user, navigate, loadUsers])

  return (
    <div className="space-y-4">
      <h2 className="text-2xl font-bold text-slate-900">Admin ? Users</h2>
      {error && (
        <div className="rounded-lg bg-red-100 p-3 text-sm text-red-700" role="alert">
          {error}
        </div>
      )}
      {loading ? (
        <p className="py-8 text-center text-sm text-slate-500">Loading...</p>
      ) : (
        <>
          <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
            <table className="w-full border-collapse text-left text-sm">
              <thead className="bg-slate-50 text-slate-700">
                <tr>
                  <th className="border-b border-slate-200 px-4 py-3 font-semibold">ID</th>
                  <th className="border-b border-slate-200 px-4 py-3 font-semibold">Username</th>
                  <th className="border-b border-slate-200 px-4 py-3 font-semibold">Email</th>
                  <th className="border-b border-slate-200 px-4 py-3 font-semibold">Role</th>
                  <th className="border-b border-slate-200 px-4 py-3 font-semibold">Phone</th>
                </tr>
              </thead>
              <tbody>
                {users.map((u) => (
                  <tr key={u.id} className="border-b border-slate-100 last:border-b-0">
                    <td className="px-4 py-3">{u.id}</td>
                    <td className="px-4 py-3">{u.username}</td>
                    <td className="px-4 py-3">{u.email}</td>
                    <td className="px-4 py-3">{u.role}</td>
                    <td className="px-4 py-3">{u.phone ?? '?'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={offset <= 0}
              onClick={() => void loadUsers(Math.max(0, offset - PAGE_SIZE))}
              className="rounded border border-slate-300 bg-white px-3 py-1 text-sm disabled:opacity-50"
            >
              Prev
            </button>
            <button
              type="button"
              disabled={users.length < PAGE_SIZE}
              onClick={() => void loadUsers(offset + PAGE_SIZE)}
              className="rounded border border-slate-300 bg-white px-3 py-1 text-sm disabled:opacity-50"
            >
              Next
            </button>
          </div>
        </>
      )}
    </div>
  )
}
